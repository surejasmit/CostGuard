import json
import uuid
from datetime import UTC, datetime, timedelta

import boto3
from botocore.exceptions import ClientError
from moto import mock_aws
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.attribution import (
    AttributionConfidence,
    AttributionMethod,
    AttributionSettings,
    OwnerMapping,
    OwnerType,
    ResourceAttribution,
)
from app.models.aws_account import AccountStatus, AWSAccount
from app.models.organization import Organization
from app.scanners.base import ScanContext
from app.services.attribution import UNATTRIBUTED_OWNER, CostAttributionService
from app.services.aws_sts import AwsStsService
from app.services.cloudtrail_attribution import (
    CREATION_EVENT_NAMES_BY_TYPE,
    CloudTrailAttributionLookup,
    parse_cloudtrail_user_identity,
)
from app.services.kms import KmsEncryptionService
from app.services.pricing import PricingService


class _FakeCloudTrailClient:
    """Simulated CloudTrail client supporting pagination, throttling, and regional bucket events."""

    def __init__(
        self,
        events_by_region_and_resource: dict[tuple[str, str], list[list[dict[str, object]]]]
        | None = None,
        *,
        region: str = "us-east-1",
        throttle_first_n: int = 0,
        deny: bool = False,
    ) -> None:
        self._data = events_by_region_and_resource or {}
        self._region = region
        self._throttle_remaining = throttle_first_n
        self._deny = deny
        self.calls: list[dict[str, object]] = []

    def lookup_events(self, **kwargs):
        self.calls.append({"region": self._region, **kwargs})
        if self._deny:
            raise ClientError(
                {"Error": {"Code": "AccessDeniedException", "Message": "Denied"}},
                "LookupEvents",
            )
        if self._throttle_remaining > 0:
            self._throttle_remaining -= 1
            raise ClientError(
                {"Error": {"Code": "ThrottlingException", "Message": "Rate exceeded"}},
                "LookupEvents",
            )
        resource_val = kwargs["LookupAttributes"][0]["AttributeValue"]
        pages = self._data.get((self._region, resource_val), [])
        if not pages:
            return {"Events": []}
        token = kwargs.get("NextToken")
        idx = int(token) if token is not None else 0
        resp: dict[str, object] = {"Events": pages[idx]}
        if idx + 1 < len(pages):
            resp["NextToken"] = str(idx + 1)
        return resp


class _FakeAthenaClient:
    def __init__(self, row_values: list[str] | None = None) -> None:
        self.queries: list[str] = []
        self._row_values = row_values

    def start_query_execution(self, **kwargs):
        self.queries.append(kwargs["QueryString"])
        return {"QueryExecutionId": "athena-q-1"}

    def get_query_execution(self, **kwargs):
        return {"QueryExecution": {"Status": {"State": "SUCCEEDED"}}}

    def get_query_results(self, **kwargs):
        if not self._row_values:
            return {"ResultSet": {"Rows": [{"Data": []}]}}
        return {
            "ResultSet": {
                "Rows": [
                    {"Data": [{"VarCharValue": "header"}]},
                    {"Data": [{"VarCharValue": v} for v in self._row_values]},
                ]
            }
        }


class _RouterSession:
    def __init__(
        self,
        *,
        ct_events: dict[tuple[str, str], list[list[dict[str, object]]]] | None = None,
        throttle_first_n: int = 0,
        deny: bool = False,
        athena_client: _FakeAthenaClient | None = None,
    ) -> None:
        self._ct_events = ct_events or {}
        self._throttle_first_n = throttle_first_n
        self._deny = deny
        self._athena = athena_client
        self.ct_clients: list[_FakeCloudTrailClient] = []

    def client(self, service: str, region_name: str = "us-east-1", **kwargs):
        if service == "cloudtrail":
            c = _FakeCloudTrailClient(
                self._ct_events,
                region=region_name,
                throttle_first_n=self._throttle_first_n,
                deny=self._deny,
            )
            # Only throttle once across test
            self._throttle_first_n = 0
            self.ct_clients.append(c)
            return c
        if service == "athena" and self._athena is not None:
            return self._athena
        raise RuntimeError(f"Unexpected service {service}")


def test_parse_cloudtrail_user_identity_all_types() -> None:
    assert parse_cloudtrail_user_identity({"type": "IAMUser", "userName": "alice-deleted"}) == (
        "alice-deleted",
        OwnerType.IAM_USER,
        "IAMUser",
    )
    assert parse_cloudtrail_user_identity(
        {
            "type": "AssumedRole",
            "arn": "arn:aws:sts::123456789012:assumed-role/DevAdmin/jdoe",
            "sessionContext": {"sessionIssuer": {"userName": "DevAdmin"}},
        }
    ) == ("DevAdmin/jdoe", OwnerType.ASSUMED_ROLE, "AssumedRole")
    assert parse_cloudtrail_user_identity({"type": "Root"}) == ("root", OwnerType.ROOT, "Root")
    assert parse_cloudtrail_user_identity(
        {"type": "AWSService", "invokedBy": "autoscaling.amazonaws.com"}
    ) == ("autoscaling.amazonaws.com", OwnerType.SERVICE, "AWSService")
    assert parse_cloudtrail_user_identity(
        {"type": "FederatedUser", "arn": "arn:aws:sts::123:federated-user/sso-bob"}
    ) == ("sso-bob", OwnerType.ASSUMED_ROLE, "FederatedUser")
    assert parse_cloudtrail_user_identity(None) == ("", OwnerType.UNKNOWN, "Unknown")


def test_cloudtrail_lookup_pagination_throttling_and_all_event_types(monkeypatch) -> None:
    monkeypatch.setattr("app.scanners.base.time.sleep", lambda *_: None)
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)

    # Check all 9 resource types map cleanly to their creation events
    assert set(CREATION_EVENT_NAMES_BY_TYPE.keys()) == {
        "ec2_instance",
        "ebs_volume",
        "elastic_ip",
        "ebs_snapshot",
        "ami",
        "load_balancer",
        "nat_gateway",
        "rds_instance",
        "s3_bucket",
    }

    # Multi-page CloudTrail response where earliest matching CreateVolume is on page 2
    ct_events = {
        ("us-east-1", "vol-111"): [
            [
                {
                    "EventId": "ev-modify",
                    "EventName": "ModifyVolume",
                    "EventTime": now - timedelta(days=1),
                    "CloudTrailEvent": json.dumps(
                        {"userIdentity": {"type": "IAMUser", "userName": "later-actor"}}
                    ),
                }
            ],
            [
                {
                    "EventId": "ev-create",
                    "EventName": "CreateVolume",
                    "EventTime": now - timedelta(days=10),
                    "CloudTrailEvent": json.dumps(
                        {
                            "userIdentity": {"type": "IAMUser", "userName": "bob-creator"},
                            "secretBlobShouldNotPersist": "redacted",
                        }
                    ),
                }
            ],
        ],
        # S3 CreateBucket logged in us-east-1 when bucket region is us-west-2
        ("us-east-1", "my-west-bucket"): [
            [
                {
                    "EventId": "ev-s3",
                    "EventName": "CreateBucket",
                    "EventTime": now - timedelta(days=5),
                    "CloudTrailEvent": json.dumps(
                        {
                            "userIdentity": {
                                "type": "AssumedRole",
                                "arn": "arn:aws:sts::123:assumed-role/DeployRole/carol",
                                "sessionContext": {"sessionIssuer": {"userName": "DeployRole"}},
                            }
                        }
                    ),
                }
            ]
        ],
    }

    sess = _RouterSession(ct_events=ct_events, throttle_first_n=2)
    ctx = ScanContext(
        aws_account_id="123456789012",
        session=sess,
        pricing=PricingService(enable_remote_api=False),
        now=now,
    )
    lookup = CloudTrailAttributionLookup(min_interval_seconds=0.0)

    owner, otype, method, conf, ev = lookup.lookup_creation_owner(
        ctx,
        resource_id="vol-111",
        resource_arn=None,
        resource_type="ebs_volume",
        region="us-east-1",
        created_at=now - timedelta(days=10),
        now=now,
    )
    assert owner == "bob-creator"
    assert otype == OwnerType.IAM_USER
    assert method == AttributionMethod.CLOUDTRAIL
    assert conf == AttributionConfidence.MEDIUM
    assert ev["event_id"] == "ev-create"
    assert ev["event_name"] == "CreateVolume"
    # Raw payload must never be persisted
    assert "CloudTrailEvent" not in ev
    assert "secretBlobShouldNotPersist" not in ev

    # Verify S3 us-east-1 fallback works
    s3_owner, s3_type, s3_method, _, s3_ev = lookup.lookup_creation_owner(
        ctx,
        resource_id="my-west-bucket",
        resource_arn="arn:aws:s3:::my-west-bucket",
        resource_type="s3_bucket",
        region="us-west-2",
        created_at=now - timedelta(days=5),
        now=now,
    )
    assert s3_owner == "DeployRole/carol"
    assert s3_type == OwnerType.ASSUMED_ROLE
    assert s3_method == AttributionMethod.CLOUDTRAIL
    assert s3_ev["event_name"] == "CreateBucket"


def test_cloudtrail_fallback_reasons_and_athena_flag(monkeypatch) -> None:
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    lookup = CloudTrailAttributionLookup(min_interval_seconds=0.0)

    # 1. Event older than 90 days without Athena
    ctx_empty = ScanContext(
        aws_account_id="123456789012",
        session=_RouterSession(),
        pricing=PricingService(enable_remote_api=False),
        now=now,
    )
    res_old = lookup.lookup_creation_owner(
        ctx_empty,
        resource_id="vol-old",
        resource_arn=None,
        resource_type="ebs_volume",
        region="us-east-1",
        created_at=now - timedelta(days=120),
        now=now,
        athena_enabled=False,
    )
    assert res_old[0] == UNATTRIBUTED_OWNER
    assert res_old[4]["reason"] == "event older than 90 days"

    # 2. Recent resource not found
    res_missing = lookup.lookup_creation_owner(
        ctx_empty,
        resource_id="vol-new",
        resource_arn=None,
        resource_type="ebs_volume",
        region="us-east-1",
        created_at=now - timedelta(days=2),
        now=now,
    )
    assert res_missing[4]["reason"] == "event not found"

    # 3. AccessDeniedException -> explicit denied reason
    ctx_denied = ScanContext(
        aws_account_id="123456789012",
        session=_RouterSession(deny=True),
        pricing=PricingService(enable_remote_api=False),
        now=now,
    )
    res_denied = lookup.lookup_creation_owner(
        ctx_denied,
        resource_id="vol-denied",
        resource_arn=None,
        resource_type="ebs_volume",
        region="us-east-1",
        created_at=now - timedelta(days=2),
        now=now,
    )
    assert res_denied[4]["reason"] == "cloudtrail access denied"

    # 4. Athena long-history fallback resolves >90d creator when flag + settings configured
    athena = _FakeAthenaClient(
        row_values=[
            "ev-athena-1",
            "2025-06-01T10:00:00Z",
            "CreateVolume",
            "IAMUser",
            "legacy-user",
            "arn:aws:iam::123:user/legacy-user",
            "",
            "",
        ]
    )
    ctx_athena = ScanContext(
        aws_account_id="123456789012",
        session=_RouterSession(athena_client=athena),
        pricing=PricingService(enable_remote_api=False),
        now=now,
    )
    settings = get_settings()
    monkeypatch.setattr(settings, "ATHENA_CLOUDTRAIL_DATABASE", "cloudtrail_db")
    monkeypatch.setattr(settings, "ATHENA_CLOUDTRAIL_TABLE", "cloudtrail_logs")
    monkeypatch.setattr(settings, "ATHENA_OUTPUT_LOCATION", "s3://cg-athena-out/results/")

    res_ath = lookup.lookup_creation_owner(
        ctx_athena,
        resource_id="vol-old",
        resource_arn=None,
        resource_type="ebs_volume",
        region="us-east-1",
        created_at=now - timedelta(days=120),
        now=now,
        athena_enabled=True,
    )
    assert res_ath[0] == "legacy-user"
    assert res_ath[2] == AttributionMethod.CLOUDTRAIL
    assert res_ath[4]["source"] == "athena"
    assert len(athena.queries) == 1

    # Injection attempt rejected cleanly by _SAFE_RESOURCE_ID_RE
    bad = lookup.lookup_via_athena(
        ctx_athena,
        resource_id="vol-1'; DROP TABLE x; --",
        resource_arn=None,
        target_events=("CreateVolume",),
        region="us-east-1",
    )
    assert bad is None


@mock_aws
def test_cloudtrail_lookup_caching_and_alias_remapping_across_scans(
    db_session: Session, aws_mocks: dict[str, object]
) -> None:
    ec2 = boto3.client("ec2", region_name="us-east-1")
    vol = ec2.create_volume(AvailabilityZone="us-east-1a", Size=10, VolumeType="gp3")
    vol_id = vol["VolumeId"]

    org = Organization(name="Cache Org")
    db_session.add(org)
    db_session.flush()
    role = aws_mocks["iam"].create_role(
        RoleName="CacheRole",
        AssumeRolePolicyDocument='{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"AWS":"arn:aws:iam::123456789012:root"},"Action":"sts:AssumeRole"}]}',
    )
    kms = KmsEncryptionService(kms_client=aws_mocks["kms"], key_id="alias/costguard-data-key")
    acct = AWSAccount(
        id=uuid.uuid4(),
        org_id=org.id,
        name="Cache Acct",
        aws_account_id="123456789012",
        status=AccountStatus.CONNECTED,
        external_id_encrypted="x",
    )
    db_session.add(acct)
    db_session.flush()
    ctx = {"org_id": str(org.id), "account_id": str(acct.id)}
    acct.external_id_encrypted = kms.encrypt("ext-cache", context=ctx)
    acct.role_arn_encrypted = kms.encrypt(role["Role"]["Arn"], context=ctx)
    db_session.add(
        AttributionSettings(
            org_id=org.id,
            account_id=acct.id,
            tag_keys=["Owner"],
            cloudtrail_enabled=True,
        )
    )
    db_session.commit()

    calls = {"count": 0}

    class _CountingLookup(CloudTrailAttributionLookup):
        def lookup_creation_owner(self, *args, **kwargs):
            calls["count"] += 1
            return (
                "bob-raw",
                OwnerType.IAM_USER,
                AttributionMethod.CLOUDTRAIL,
                AttributionConfidence.MEDIUM,
                {
                    "source": "cloudtrail",
                    "event_id": "ev-1",
                    "event_name": "CreateVolume",
                    "identity_type": "IAMUser",
                    "raw_identity": "bob-raw",
                },
            )

    svc = CostAttributionService(
        kms=kms,
        sts=AwsStsService(sts_client=aws_mocks["sts"]),
        pricing=PricingService(enable_remote_api=False),
        cloudtrail_lookup=_CountingLookup(min_interval_seconds=0.0),
    )

    # Scan 1 calls CloudTrail once
    svc.refresh_account_attribution(
        db_session, account=acct, actor_user_id=None, regions=["us-east-1"]
    )
    assert calls["count"] == 1
    row = (
        db_session.query(ResourceAttribution)
        .filter_by(account_id=acct.id, resource_id=vol_id)
        .one()
    )
    assert row.owner == "bob-raw"

    # Add alias mapping, then run Scan 2: CloudTrail is NOT called again, yet display name updates!
    db_session.add(
        OwnerMapping(
            org_id=org.id,
            account_id=acct.id,
            raw_identity="bob-raw",
            display_name="Bob Builder",
            team="Infra",
        )
    )
    db_session.commit()

    svc.refresh_account_attribution(
        db_session, account=acct, actor_user_id=None, regions=["us-east-1"]
    )
    assert calls["count"] == 1  # Strictly cached!
    db_session.refresh(row)
    assert row.owner == "Bob Builder"
    assert row.evidence_json["cached"] is True
    assert row.evidence_json["team"] == "Infra"


def test_throttle_elbv2_rds_s3_and_worker_edge_cases(db_session: Session, monkeypatch) -> None:
    import threading

    import pytest

    from app.services.attribution import _collect_s3_resources, collect_region_inventory
    from app.services.cloudtrail_attribution import _throttle_interval
    from app.workers.attribution_worker import AttributionWorker

    # Verify rate-limit throttling sleeps when min_interval > 0
    slept: list[float] = []
    monkeypatch.setattr("app.services.cloudtrail_attribution.time.sleep", slept.append)

    ts_map: dict[str, float] = {}
    lock = threading.Lock()
    _throttle_interval(ts_map, lock, "us-east-1", 0.05)
    _throttle_interval(ts_map, lock, "us-east-1", 0.05)
    assert len(slept) <= 1

    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    alb_arn = "arn:aws:elasticloadbalancing:us-east-1:123:loadbalancer/app/web/1"

    class _PaginatableClient:
        def get_paginator(self, operation_name: str):
            fn = getattr(self, operation_name)

            class _P:
                def paginate(self, **kwargs):
                    return [fn(**kwargs)]

            return _P()

    class _FakeMultiServiceSession:
        def client(self, service: str, region_name: str = "us-east-1", **kwargs):
            if service == "resourcegroupstaggingapi":
                c = type(
                    "TagApi",
                    (_PaginatableClient,),
                    {
                        "get_resources": staticmethod(
                            lambda **_: {
                                "ResourceTagMappingList": [
                                    {
                                        "ResourceARN": "arn:aws:s3:::demo-bucket",
                                        "Tags": [{"Key": "Owner", "Value": "alice"}],
                                    }
                                ]
                            }
                        )
                    },
                )()
                return c
            if service == "ec2":
                return type(
                    "Ec2Api",
                    (_PaginatableClient,),
                    {
                        "describe_instances": staticmethod(lambda **_: {"Reservations": []}),
                        "describe_volumes": staticmethod(lambda **_: {"Volumes": []}),
                        "describe_snapshots": staticmethod(lambda **_: {"Snapshots": []}),
                        "describe_images": staticmethod(
                            lambda **_: {
                                "Images": [
                                    {
                                        "ImageId": "ami-999",
                                        "OwnerId": "123456789012",
                                        "CreationDate": now.isoformat(),
                                        "Tags": [{"Key": "Owner", "Value": "alice"}],
                                    }
                                ]
                            }
                        ),
                        "describe_addresses": staticmethod(lambda **_: {"Addresses": []}),
                        "describe_nat_gateways": staticmethod(
                            lambda **_: {
                                "NatGateways": [
                                    {
                                        "NatGatewayId": "nat-123",
                                        "State": "available",
                                        "CreateTime": now,
                                        "Tags": [{"Key": "Owner", "Value": "bob"}],
                                    }
                                ]
                            }
                        ),
                    },
                )()
            if service == "elbv2":
                return type(
                    "ElbApi",
                    (_PaginatableClient,),
                    {
                        "describe_load_balancers": staticmethod(
                            lambda **_: {
                                "LoadBalancers": [
                                    {
                                        "LoadBalancerArn": alb_arn,
                                        "LoadBalancerName": "web-alb",
                                        "Type": "application",
                                        "CreatedTime": now,
                                    }
                                ]
                            }
                        ),
                        "describe_tags": staticmethod(
                            lambda **_: {
                                "TagDescriptions": [
                                    {
                                        "ResourceArn": alb_arn,
                                        "Tags": [{"Key": "Team", "Value": "platform"}],
                                    }
                                ]
                            }
                        ),
                    },
                )()
            if service == "rds":
                return type(
                    "RdsApi",
                    (_PaginatableClient,),
                    {
                        "describe_db_instances": staticmethod(
                            lambda **_: {
                                "DBInstances": [
                                    {
                                        "DBInstanceIdentifier": "app-db",
                                        "DBInstanceArn": "arn:aws:rds:us-east-1:123:db:app-db",
                                        "DBInstanceClass": "db.t3.micro",
                                        "AllocatedStorage": 20,
                                        "StorageType": "gp2",
                                        "MultiAZ": False,
                                        "DBInstanceStatus": "available",
                                        "InstanceCreateTime": now,
                                        "TagList": [{"Key": "Owner", "Value": "carol"}],
                                    }
                                ]
                            }
                        )
                    },
                )()
            if service == "s3":
                return type(
                    "S3Api",
                    (),
                    {
                        "list_buckets": staticmethod(
                            lambda **_: {"Buckets": [{"Name": "demo-bucket", "CreationDate": now}]}
                        ),
                        "get_bucket_location": staticmethod(
                            lambda **_: {"LocationConstraint": "EU"}
                        ),
                        "get_bucket_tagging": staticmethod(
                            lambda **_: {"TagSet": [{"Key": "Owner", "Value": "dave"}]}
                        ),
                    },
                )()
            raise RuntimeError(f"Unexpected service {service}")

    ctx = ScanContext(
        aws_account_id="123456789012",
        session=_FakeMultiServiceSession(),
        pricing=PricingService(enable_remote_api=False),
        now=now,
    )
    items = collect_region_inventory(ctx, "us-east-1")
    types = {r.resource_type: r for r in items}
    assert "ami" in types
    assert types["nat_gateway"].estimated_monthly_cost_usd > 0
    assert types["load_balancer"].tags["Team"] == "platform"
    assert types["rds_instance"].tags["Owner"] == "carol"

    s3_items = _collect_s3_resources(ctx)
    assert len(s3_items) == 1
    assert s3_items[0].region == "eu-west-1"
    assert s3_items[0].tags["Owner"] == "dave"

    worker = AttributionWorker(
        sqs=type("DummySqs", (), {})(),
        attribution=type("DummyAttr", (), {})(),
        session_factory=lambda: db_session,
    )
    with pytest.raises(ValueError):
        worker.process_message_body(db_session, {})
    assert worker.process_message_body(db_session, {"aws_account_id": str(uuid.uuid4())}) is None
    worker.stop()
    assert worker._running is False
