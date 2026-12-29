import logging
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.attribution import (
    DEFAULT_ATTRIBUTION_TAG_KEYS,
    AttributionConfidence,
    AttributionMethod,
    AttributionSettings,
    OwnerCostDaily,
    OwnerMapping,
    OwnerType,
    ResourceAttribution,
)
from app.models.aws_account import AccountStatus, AWSAccount
from app.models.finding import Finding, FindingStatus
from app.scanners.base import ScanContext, paginate, tags_to_dict, with_backoff
from app.scanners.registry import list_enabled_regions
from app.services.audit import record_audit_event
from app.services.aws_sts import AwsStsService
from app.services.cloudtrail_attribution import CloudTrailAttributionLookup, _apply_owner_mapping
from app.services.cost_explorer import CostExplorerReconciliationService
from app.services.entitlements import Feature, has_feature
from app.services.iac_detection import detect_iac_from_tags, merge_iac_into_evidence
from app.services.kms import KmsEncryptionService
from app.services.pricing import PricingService

logger = logging.getLogger(__name__)

UNATTRIBUTED_OWNER = "Unattributed"


def _parse_iso_dt(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, str) and value:
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
        except ValueError:
            return None
    return None


@dataclass(frozen=True)
class InventoriedResource:
    resource_id: str
    resource_arn: str | None
    resource_type: str
    region: str
    estimated_monthly_cost_usd: Decimal
    tags: dict[str, str] = field(default_factory=dict)
    created_at: datetime | None = None


@dataclass(frozen=True)
class AttributionResolution:
    owner: str
    owner_type: OwnerType
    method: AttributionMethod
    confidence: AttributionConfidence
    evidence_json: dict[str, Any]


def parse_created_by_identity(raw_value: str) -> tuple[str, OwnerType]:
    """Parse AWS `aws:createdBy` or plain tag identities into `(identity, owner_type)`."""
    val = raw_value.strip()
    if ":" not in val:
        return val, OwnerType.IAM_USER

    prefix, _, rest = val.partition(":")
    prefix_lower = prefix.lower()
    parts = [p for p in rest.split(":") if p]
    if prefix_lower == "iamuser":
        return (parts[-1] if parts else val), OwnerType.IAM_USER
    if prefix_lower == "assumedrole":
        if len(parts) >= 2:
            return f"{parts[-2]}/{parts[-1]}", OwnerType.ASSUMED_ROLE
        return (parts[-1] if parts else val), OwnerType.ASSUMED_ROLE
    if prefix_lower == "root":
        return "root", OwnerType.ROOT
    if prefix_lower == "awsservice":
        return (parts[-1] if parts else "aws-service"), OwnerType.SERVICE
    return val, OwnerType.UNKNOWN


def resolve_owner_from_tags(
    tags: dict[str, str],
    *,
    tag_keys: list[str],
    mappings: dict[str, OwnerMapping] | None = None,
) -> AttributionResolution:
    """Resolve resource owner from tags using priority-ordered keys and optional alias mappings."""
    lowered_tags = {k.lower(): (k, v.strip()) for k, v in tags.items() if v and v.strip()}
    matching_tags: dict[str, str] = {}
    chosen_key: str | None = None
    chosen_val: str | None = None

    for key in tag_keys:
        found = lowered_tags.get(key.lower())
        if found:
            orig_key, orig_val = found
            matching_tags[orig_key] = orig_val
            if chosen_key is None:
                chosen_key = orig_key
                chosen_val = orig_val

    if chosen_key is None or chosen_val is None:
        return AttributionResolution(
            owner=UNATTRIBUTED_OWNER,
            owner_type=OwnerType.UNKNOWN,
            method=AttributionMethod.NONE,
            confidence=AttributionConfidence.NONE,
            evidence_json={"reason": "no_owner_tag", "checked_tag_keys": list(tag_keys)},
        )

    parsed_identity, owner_type = parse_created_by_identity(chosen_val)
    mapped: OwnerMapping | None = None
    if mappings:
        mapped = mappings.get(parsed_identity.lower()) or mappings.get(chosen_val.lower())

    resolved_owner = mapped.display_name if mapped else parsed_identity
    evidence: dict[str, Any] = {
        "tag_key": chosen_key,
        "tag_value": chosen_val,
        "raw_identity": parsed_identity,
    }
    if len(matching_tags) > 1:
        evidence["all_matching_tags"] = matching_tags
    if mapped:
        evidence["mapped_from"] = mapped.raw_identity
        if mapped.team:
            evidence["team"] = mapped.team

    return AttributionResolution(
        owner=resolved_owner,
        owner_type=owner_type,
        method=AttributionMethod.TAG,
        confidence=AttributionConfidence.HIGH,
        evidence_json=evidence,
    )


def _fetch_bulk_tags(ctx: ScanContext, region: str) -> dict[str, dict[str, str]]:
    """Fetch ResourceGroupsTaggingAPI tag map `{arn: {k: v}}`, returning empty map if denied."""
    arn_tags: dict[str, dict[str, str]] = {}
    try:
        client = ctx.client("resourcegroupstaggingapi", region)
        for page in paginate(client, "get_resources", "ResourceTagMappingList"):
            arn = page.get("ResourceARN")
            if arn:
                arn_tags[arn] = tags_to_dict(page.get("Tags"))
    except (ClientError, BotoCoreError) as exc:
        logger.debug("Bulk tag lookup skipped in %s: %s", region, type(exc).__name__)
    return arn_tags


def _collect_ec2_resources(
    ctx: ScanContext, region: str, bulk_tags: dict[str, dict[str, str]]
) -> list[InventoriedResource]:
    items: list[InventoriedResource] = []
    ec2 = ctx.client("ec2", region)

    # EC2 instances
    for res in paginate(ec2, "describe_instances", "Reservations"):
        for inst in res.get("Instances", []):
            state = inst.get("State", {}).get("Name", "")
            if state == "terminated":
                continue
            inst_id = inst["InstanceId"]
            inst_type = str(inst.get("InstanceType", "t3.micro"))
            arn = f"arn:aws:ec2:{region}:{ctx.aws_account_id}:instance/{inst_id}"
            tags = {**bulk_tags.get(arn, {}), **tags_to_dict(inst.get("Tags"))}
            cost = (
                ctx.pricing.estimate_ec2_monthly_cost(region, inst_type)
                if state == "running"
                else Decimal("0.00")
            )
            items.append(
                InventoriedResource(
                    resource_id=inst_id,
                    resource_arn=arn,
                    resource_type="ec2_instance",
                    region=region,
                    estimated_monthly_cost_usd=cost,
                    tags=tags,
                    created_at=_parse_iso_dt(inst.get("LaunchTime")),
                )
            )

    # EBS volumes
    for vol in paginate(ec2, "describe_volumes", "Volumes"):
        vol_id = vol["VolumeId"]
        size_gb = int(vol.get("Size", 0))
        vtype = str(vol.get("VolumeType", "gp2"))
        arn = f"arn:aws:ec2:{region}:{ctx.aws_account_id}:volume/{vol_id}"
        tags = {**bulk_tags.get(arn, {}), **tags_to_dict(vol.get("Tags"))}
        items.append(
            InventoriedResource(
                resource_id=vol_id,
                resource_arn=arn,
                resource_type="ebs_volume",
                region=region,
                estimated_monthly_cost_usd=ctx.pricing.estimate_ebs_monthly_cost(
                    region, vtype, size_gb
                ),
                tags=tags,
                created_at=_parse_iso_dt(vol.get("CreateTime")),
            )
        )

    # EBS snapshots owned by self
    for snap in paginate(ec2, "describe_snapshots", "Snapshots", OwnerIds=["self"]):
        snap_owner = snap.get("OwnerId")
        if (
            ctx.aws_account_id
            and ctx.aws_account_id != "000000000000"
            and snap_owner
            and snap_owner != ctx.aws_account_id
        ):
            continue
        snap_id = snap["SnapshotId"]
        size_gb = int(snap.get("VolumeSize", 0))
        arn = f"arn:aws:ec2:{region}:{ctx.aws_account_id}:snapshot/{snap_id}"
        tags = {**bulk_tags.get(arn, {}), **tags_to_dict(snap.get("Tags"))}
        items.append(
            InventoriedResource(
                resource_id=snap_id,
                resource_arn=arn,
                resource_type="ebs_snapshot",
                region=region,
                estimated_monthly_cost_usd=ctx.pricing.estimate_snapshot_monthly_cost(
                    region, size_gb
                ),
                tags=tags,
                created_at=_parse_iso_dt(snap.get("StartTime")),
            )
        )

    # AMIs owned by self (monitored for CloudTrail CreateImage creator attribution)
    try:
        img_resp = with_backoff(ec2.describe_images, Owners=["self"])
        for img in img_resp.get("Images", []):
            img_owner = img.get("OwnerId")
            if (
                ctx.aws_account_id
                and ctx.aws_account_id != "000000000000"
                and img_owner
                and img_owner != ctx.aws_account_id
            ):
                continue
            img_id = img.get("ImageId")
            if not img_id:
                continue
            arn = f"arn:aws:ec2:{region}:{ctx.aws_account_id}:image/{img_id}"
            tags = {**bulk_tags.get(arn, {}), **tags_to_dict(img.get("Tags"))}
            items.append(
                InventoriedResource(
                    resource_id=img_id,
                    resource_arn=arn,
                    resource_type="ami",
                    region=region,
                    estimated_monthly_cost_usd=Decimal("0.00"),
                    tags=tags,
                    created_at=_parse_iso_dt(img.get("CreationDate")),
                )
            )
    except (ClientError, BotoCoreError):
        pass

    # Elastic IPs
    eip_resp = with_backoff(ec2.describe_addresses)
    for addr in eip_resp.get("Addresses", []):
        alloc_id = addr.get("AllocationId") or addr.get("PublicIp", "unknown")
        arn = f"arn:aws:ec2:{region}:{ctx.aws_account_id}:elastic-ip/{alloc_id}"
        tags = {**bulk_tags.get(arn, {}), **tags_to_dict(addr.get("Tags"))}
        is_idle = not (
            addr.get("AssociationId") or addr.get("InstanceId") or addr.get("NetworkInterfaceId")
        )
        cost = ctx.pricing.estimate_eip_monthly_cost(region) if is_idle else Decimal("0.00")
        items.append(
            InventoriedResource(
                resource_id=alloc_id,
                resource_arn=arn,
                resource_type="elastic_ip",
                region=region,
                estimated_monthly_cost_usd=cost,
                tags=tags,
            )
        )

    # NAT Gateways
    for ngw in paginate(ec2, "describe_nat_gateways", "NatGateways"):
        if ngw.get("State") not in {"available", "pending"}:
            continue
        ngw_id = ngw["NatGatewayId"]
        arn = f"arn:aws:ec2:{region}:{ctx.aws_account_id}:natgateway/{ngw_id}"
        tags = {**bulk_tags.get(arn, {}), **tags_to_dict(ngw.get("Tags"))}
        items.append(
            InventoriedResource(
                resource_id=ngw_id,
                resource_arn=arn,
                resource_type="nat_gateway",
                region=region,
                estimated_monthly_cost_usd=ctx.pricing.estimate_nat_gateway_monthly_cost(region),
                tags=tags,
                created_at=_parse_iso_dt(ngw.get("CreateTime")),
            )
        )

    return items


def _collect_elbv2_resources(
    ctx: ScanContext, region: str, bulk_tags: dict[str, dict[str, str]]
) -> list[InventoriedResource]:
    items: list[InventoriedResource] = []
    elbv2 = ctx.client("elbv2", region)
    lbs = paginate(elbv2, "describe_load_balancers", "LoadBalancers")
    if not lbs:
        return items

    arns = [lb["LoadBalancerArn"] for lb in lbs if lb.get("LoadBalancerArn")]
    lb_tags_map: dict[str, dict[str, str]] = {}
    for idx in range(0, len(arns), 20):
        chunk = arns[idx : idx + 20]
        try:
            resp = with_backoff(elbv2.describe_tags, ResourceArns=chunk)
            for desc in resp.get("TagDescriptions", []):
                lb_tags_map[desc["ResourceArn"]] = tags_to_dict(desc.get("Tags"))
        except (ClientError, BotoCoreError):
            pass

    for lb in lbs:
        lb_arn = lb.get("LoadBalancerArn", "")
        lb_name = lb.get("LoadBalancerName", lb_arn)
        lb_type = str(lb.get("Type", "application")).lower()
        tags = {**bulk_tags.get(lb_arn, {}), **lb_tags_map.get(lb_arn, {})}
        items.append(
            InventoriedResource(
                resource_id=lb_name,
                resource_arn=lb_arn or None,
                resource_type="load_balancer",
                region=region,
                estimated_monthly_cost_usd=ctx.pricing.estimate_lb_monthly_cost(region, lb_type),
                tags=tags,
                created_at=_parse_iso_dt(lb.get("CreatedTime")),
            )
        )
    return items


def _collect_rds_resources(
    ctx: ScanContext, region: str, bulk_tags: dict[str, dict[str, str]]
) -> list[InventoriedResource]:
    items: list[InventoriedResource] = []
    rds = ctx.client("rds", region)
    for db_inst in paginate(rds, "describe_db_instances", "DBInstances"):
        db_id = db_inst["DBInstanceIdentifier"]
        arn = db_inst.get("DBInstanceArn") or (
            f"arn:aws:rds:{region}:{ctx.aws_account_id}:db:{db_id}"
        )
        tags = dict(bulk_tags.get(arn, {}))
        if db_inst.get("TagList"):
            tags.update(tags_to_dict(db_inst.get("TagList")))
        else:
            try:
                tag_resp = with_backoff(rds.list_tags_for_resource, ResourceName=arn)
                tags.update(tags_to_dict(tag_resp.get("TagList")))
            except (ClientError, BotoCoreError):
                pass
        cost = ctx.pricing.estimate_rds_total_monthly_cost(
            region=region,
            db_instance_class=str(db_inst.get("DBInstanceClass", "db.t3.micro")),
            allocated_storage_gb=int(db_inst.get("AllocatedStorage", 0)),
            storage_type=str(db_inst.get("StorageType", "gp2")),
            multi_az=bool(db_inst.get("MultiAZ", False)),
            status=str(db_inst.get("DBInstanceStatus", "available")),
        )
        items.append(
            InventoriedResource(
                resource_id=db_id,
                resource_arn=arn,
                resource_type="rds_instance",
                region=region,
                estimated_monthly_cost_usd=cost,
                tags=tags,
                created_at=_parse_iso_dt(db_inst.get("InstanceCreateTime")),
            )
        )
    return items


def _collect_s3_resources(ctx: ScanContext) -> list[InventoriedResource]:
    items: list[InventoriedResource] = []
    s3 = ctx.client("s3", "us-east-1")
    resp = with_backoff(s3.list_buckets)
    for bucket in resp.get("Buckets", []):
        name = bucket.get("Name")
        if not name:
            continue
        region = "us-east-1"
        try:
            loc = with_backoff(s3.get_bucket_location, Bucket=name).get("LocationConstraint")
            if loc:
                region = "eu-west-1" if loc == "EU" else str(loc)
        except (ClientError, BotoCoreError):
            pass

        tags: dict[str, str] = {}
        try:
            tag_resp = with_backoff(s3.get_bucket_tagging, Bucket=name)
            tags = tags_to_dict(tag_resp.get("TagSet"))
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code != "NoSuchTagSet":
                logger.debug("S3 tagging skipped for %s: %s", name, code)
        except BotoCoreError:
            pass

        items.append(
            InventoriedResource(
                resource_id=name,
                resource_arn=f"arn:aws:s3:::{name}",
                resource_type="s3_bucket",
                region=region,
                estimated_monthly_cost_usd=Decimal("0.00"),
                tags=tags,
                created_at=_parse_iso_dt(bucket.get("CreationDate")),
            )
        )
    return items


def collect_region_inventory(ctx: ScanContext, region: str) -> list[InventoriedResource]:
    """Collect active AWS resources, tags, and monthly cost estimates for a single region."""
    bulk_tags = _fetch_bulk_tags(ctx, region)
    resources: list[InventoriedResource] = []
    for collector in (_collect_ec2_resources, _collect_elbv2_resources, _collect_rds_resources):
        try:
            resources.extend(collector(ctx, region, bulk_tags))
        except (ClientError, BotoCoreError) as exc:
            logger.warning(
                "Inventory collector %s failed in %s: %s",
                collector.__name__,
                region,
                type(exc).__name__,
            )
    return resources


def collect_account_inventory(
    ctx: ScanContext,
    regions: list[str] | None = None,
    max_workers: int = 8,
) -> tuple[list[InventoriedResource], list[str]]:
    """Collect regional resources in parallel plus global S3 buckets."""
    target_regions = regions if regions is not None else list_enabled_regions(ctx)
    all_resources: list[InventoriedResource] = []
    if not target_regions:
        return all_resources, []

    with ThreadPoolExecutor(max_workers=min(max_workers, len(target_regions))) as pool:
        futures = {pool.submit(collect_region_inventory, ctx, reg): reg for reg in target_regions}
        for future in as_completed(futures):
            all_resources.extend(future.result())

    try:
        all_resources.extend(_collect_s3_resources(ctx))
    except (ClientError, BotoCoreError) as exc:
        logger.warning("Global S3 inventory collection failed: %s", type(exc).__name__)

    return all_resources, target_regions


class CostAttributionService:
    """Computes resource-level owner attribution, cost estimates, and daily owner snapshots."""

    def __init__(
        self,
        *,
        kms: KmsEncryptionService,
        sts: AwsStsService,
        pricing: PricingService,
        cloudtrail_lookup: CloudTrailAttributionLookup | None = None,
        cost_explorer: CostExplorerReconciliationService | None = None,
    ) -> None:
        self._kms = kms
        self._sts = sts
        self._pricing = pricing
        self._cloudtrail = cloudtrail_lookup or CloudTrailAttributionLookup()
        self._cost_explorer = cost_explorer or CostExplorerReconciliationService()

    def _resolve_resource_owner(
        self,
        *,
        res: InventoriedResource,
        existing_row: ResourceAttribution | None,
        settings_row: AttributionSettings,
        mappings: dict[str, OwnerMapping],
        scan_ctx: ScanContext,
        verify_now: datetime,
    ) -> tuple[AttributionResolution, bool, bool]:
        """Resolve owner in order: Tags -> Cached CloudTrail -> Live CloudTrail -> Fallback.

        Returns `(resolution, cache_hit, cloudtrail_queried)`.
        """
        tag_keys = list(settings_row.tag_keys)
        tag_res = resolve_owner_from_tags(res.tags, tag_keys=tag_keys, mappings=mappings)
        if tag_res.method == AttributionMethod.TAG:
            return tag_res, False, False

        # Reuse durable CloudTrail creation attribution across scans (re-applying current aliases)
        if (
            existing_row is not None
            and existing_row.method == AttributionMethod.CLOUDTRAIL
            and existing_row.owner != UNATTRIBUTED_OWNER
        ):
            raw_id = str(existing_row.evidence_json.get("raw_identity") or existing_row.owner)
            mapped_owner, map_meta = _apply_owner_mapping(raw_id, mappings)
            cached_evidence = {
                **{
                    k: v
                    for k, v in existing_row.evidence_json.items()
                    if k not in {"mapped_from", "team"}
                },
                "cached": True,
                **map_meta,
            }
            return (
                AttributionResolution(
                    owner=mapped_owner,
                    owner_type=existing_row.owner_type,
                    method=AttributionMethod.CLOUDTRAIL,
                    confidence=existing_row.confidence,
                    evidence_json=cached_evidence,
                ),
                True,
                False,
            )

        # Skip repeated CloudTrail API calls when resource already aged past 90-day retention
        if (
            existing_row is not None
            and existing_row.method == AttributionMethod.NONE
            and existing_row.evidence_json.get("reason") == "event older than 90 days"
            and not settings_row.athena_enabled
        ):
            return (
                AttributionResolution(
                    owner=UNATTRIBUTED_OWNER,
                    owner_type=OwnerType.UNKNOWN,
                    method=AttributionMethod.NONE,
                    confidence=AttributionConfidence.NONE,
                    evidence_json={**existing_row.evidence_json, "cached": True},
                ),
                True,
                False,
            )

        if not settings_row.cloudtrail_enabled:
            return (
                AttributionResolution(
                    owner=UNATTRIBUTED_OWNER,
                    owner_type=OwnerType.UNKNOWN,
                    method=AttributionMethod.NONE,
                    confidence=AttributionConfidence.NONE,
                    evidence_json={
                        "reason": "no tag",
                        "cloudtrail_checked": False,
                        "checked_tag_keys": tag_keys,
                    },
                ),
                False,
                False,
            )

        ct_owner, ct_owner_type, ct_method, ct_conf, ct_evidence = (
            self._cloudtrail.lookup_creation_owner(
                scan_ctx,
                resource_id=res.resource_id,
                resource_arn=res.resource_arn,
                resource_type=res.resource_type,
                region=res.region,
                created_at=res.created_at,
                now=verify_now,
                athena_enabled=bool(settings_row.athena_enabled),
                mappings=mappings,
            )
        )
        return (
            AttributionResolution(
                owner=ct_owner,
                owner_type=ct_owner_type,
                method=ct_method,
                confidence=ct_conf,
                evidence_json=ct_evidence,
            ),
            False,
            True,
        )

    def get_or_create_settings(
        self, db: Session, *, org_id: uuid.UUID, account_id: uuid.UUID
    ) -> AttributionSettings:
        row = db.scalar(
            select(AttributionSettings).where(AttributionSettings.account_id == account_id)
        )
        if row is None:
            row = AttributionSettings(
                org_id=org_id,
                account_id=account_id,
                tag_keys=list(DEFAULT_ATTRIBUTION_TAG_KEYS),
                cloudtrail_enabled=True,
                athena_enabled=False,
                cost_explorer_enabled=False,
                retention_days=90,
            )
            db.add(row)
            db.flush()
        return row

    def refresh_account_attribution(
        self,
        db: Session,
        *,
        account: AWSAccount,
        actor_user_id: uuid.UUID | None,
        regions: list[str] | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        if not account.role_arn_encrypted or account.status == AccountStatus.PENDING:
            raise ValueError("AWS account must be connected before attributing costs")

        verify_now = now or datetime.now(UTC)
        snap_date: date = verify_now.date()
        settings_row = self.get_or_create_settings(db, org_id=account.org_id, account_id=account.id)

        mappings_rows = list(
            db.scalars(select(OwnerMapping).where(OwnerMapping.account_id == account.id))
        )
        mappings = {m.raw_identity.lower(): m for m in mappings_rows}

        ctx_meta = {"org_id": str(account.org_id), "account_id": str(account.id)}
        role_arn = self._kms.decrypt(account.role_arn_encrypted, context=ctx_meta)
        external_id = self._kms.decrypt(account.external_id_encrypted, context=ctx_meta)

        session = self._sts.assume_role_session(
            role_arn=role_arn,
            external_id=external_id,
            session_name=f"cg-attr-{str(account.id)[:8]}",
        )
        scan_ctx = ScanContext(
            aws_account_id=account.aws_account_id or "000000000000",
            session=session,
            pricing=self._pricing,
            now=verify_now,
            endpoint_url=get_settings().AWS_ENDPOINT_URL,
        )

        resources, scanned_regions = collect_account_inventory(scan_ctx, regions=regions)

        # Map open findings to `(resource_type, region, resource_id)` + `(region, resource_id)`
        open_findings = list(
            db.scalars(
                select(Finding).where(
                    Finding.aws_account_id == account.id,
                    Finding.status == FindingStatus.OPEN,
                )
            )
        )
        waste_by_exact: dict[tuple[str, str, str], Decimal] = {}
        waste_by_id_region: dict[tuple[str, str], Decimal] = {}
        findings_by_exact: dict[tuple[str, str, str], list[Finding]] = {}
        findings_by_id_region: dict[tuple[str, str], list[Finding]] = {}
        for f in open_findings:
            exact_key = (f.resource_type, f.region, f.resource_id)
            waste_by_exact[exact_key] = (
                waste_by_exact.get(exact_key, Decimal("0.00")) + f.estimated_monthly_savings_usd
            )
            findings_by_exact.setdefault(exact_key, []).append(f)
            id_key = (f.region, f.resource_id)
            waste_by_id_region[id_key] = (
                waste_by_id_region.get(id_key, Decimal("0.00")) + f.estimated_monthly_savings_usd
            )
            findings_by_id_region.setdefault(id_key, []).append(f)

        existing_rows = list(
            db.scalars(
                select(ResourceAttribution).where(ResourceAttribution.account_id == account.id)
            )
        )
        existing_map = {(r.resource_type, r.region, r.resource_id): r for r in existing_rows}

        seen_keys: set[tuple[str, str, str]] = set()
        owner_totals: dict[str, tuple[Decimal, Decimal]] = {}
        cache_hits = 0
        cloudtrail_queries = 0

        for idx, res in enumerate(resources, start=1):
            key = (res.resource_type, res.region, res.resource_id)
            seen_keys.add(key)

            existing_row = existing_map.get(key)
            resolution, was_cached, queried_ct = self._resolve_resource_owner(
                res=res,
                existing_row=existing_row,
                settings_row=settings_row,
                mappings=mappings,
                scan_ctx=scan_ctx,
                verify_now=verify_now,
            )
            if was_cached:
                cache_hits += 1
            if queried_ct:
                cloudtrail_queries += 1

            enriched_evidence = merge_iac_into_evidence(
                resolution.evidence_json,
                tags=res.tags,
                existing_iac=(
                    resolution.evidence_json.get("iac")
                    or (existing_row.evidence_json.get("iac") if existing_row else None)
                ),
                owner=resolution.owner,
                owner_type=resolution.owner_type.value,
            )

            waste_usd = waste_by_exact.get(key)
            if waste_usd is None:
                waste_usd = waste_by_id_region.get((res.region, res.resource_id), Decimal("0.00"))

            row = existing_row
            if row is None:
                row = ResourceAttribution(
                    org_id=account.org_id,
                    account_id=account.id,
                    resource_id=res.resource_id,
                    resource_arn=res.resource_arn,
                    resource_type=res.resource_type,
                    region=res.region,
                    owner=resolution.owner,
                    owner_type=resolution.owner_type,
                    method=resolution.method,
                    confidence=resolution.confidence,
                    evidence_json=enriched_evidence,
                    estimated_monthly_cost_usd=res.estimated_monthly_cost_usd,
                    waste_monthly_cost_usd=waste_usd,
                    first_seen=verify_now,
                    last_verified=verify_now,
                )
                db.add(row)
            else:
                row.resource_arn = res.resource_arn
                row.owner = resolution.owner
                row.owner_type = resolution.owner_type
                row.method = resolution.method
                row.confidence = resolution.confidence
                row.evidence_json = enriched_evidence
                row.estimated_monthly_cost_usd = res.estimated_monthly_cost_usd
                row.waste_monthly_cost_usd = waste_usd
                row.last_verified = verify_now

            # Propagate CloudTrail/tag IaC detection onto matching open findings (across all plans)
            iac_payload = enriched_evidence.get("iac")
            if isinstance(iac_payload, dict) and iac_payload.get("managed"):
                matched_findings = findings_by_exact.get(key) or findings_by_id_region.get(
                    (res.region, res.resource_id), []
                )
                for mf in matched_findings:
                    mf.evidence = merge_iac_into_evidence(
                        mf.evidence,
                        tags=mf.tags,
                        existing_iac=iac_payload,
                        owner=resolution.owner,
                        owner_type=resolution.owner_type.value,
                    )

            est_acc, waste_acc = owner_totals.get(
                resolution.owner, (Decimal("0.00"), Decimal("0.00"))
            )
            owner_totals[resolution.owner] = (
                est_acc + res.estimated_monthly_cost_usd,
                waste_acc + waste_usd,
            )
            if idx % 50 == 0:
                db.flush()

        # Remove decommissioned resources no longer present in scanned regions
        scanned_region_set = set(scanned_regions)
        for key, old_row in existing_map.items():
            if key not in seen_keys and (regions is None or key[1] in scanned_region_set):
                db.delete(old_row)

        billed_by_owner: dict[str, Decimal] = {}
        ce_meta: dict[str, Any] = {"status": "disabled"}
        if settings_row.cost_explorer_enabled and has_feature(
            db, account.org_id, Feature.COST_EXPLORER_RECONCILIATION
        ):
            billed_by_owner, ce_meta = self._cost_explorer.fetch_monthly_billed_by_owner(
                scan_ctx,
                tag_keys=list(settings_row.tag_keys),
                mappings=mappings,
                as_of_date=snap_date,
            )

        existing_daily = {
            row.owner: row
            for row in db.scalars(
                select(OwnerCostDaily).where(
                    OwnerCostDaily.account_id == account.id,
                    OwnerCostDaily.date == snap_date,
                )
            )
        }
        all_daily_owners = set(owner_totals.keys()) | set(billed_by_owner.keys())
        for owner_name in all_daily_owners:
            est_cost, waste_cost = owner_totals.get(owner_name, (Decimal("0.00"), Decimal("0.00")))
            billed_val = (
                billed_by_owner.get(owner_name, Decimal("0.00")) if billed_by_owner else None
            )
            daily = existing_daily.get(owner_name)
            if daily is None:
                db.add(
                    OwnerCostDaily(
                        org_id=account.org_id,
                        account_id=account.id,
                        owner=owner_name,
                        date=snap_date,
                        estimated_cost=est_cost,
                        waste_cost=waste_cost,
                        billed_cost=billed_val,
                    )
                )
            else:
                daily.estimated_cost = est_cost
                daily.waste_cost = waste_cost
                if billed_val is not None:
                    daily.billed_cost = billed_val

        attributed_count = sum(1 for k in owner_totals if k != UNATTRIBUTED_OWNER)
        record_audit_event(
            db,
            org_id=account.org_id,
            actor_user_id=actor_user_id,
            action="attribution.refreshed",
            target_type="aws_account",
            target_id=str(account.id),
            details={
                "resources_inventoried": len(resources),
                "distinct_owners": attributed_count,
                "regions_scanned": len(scanned_regions),
                "cache_hits": cache_hits,
                "cloudtrail_queries": cloudtrail_queries,
                "cost_explorer_status": ce_meta.get("status"),
            },
        )
        db.commit()
        return {
            "account_id": account.id,
            "resources_inventoried": len(resources),
            "owners_count": len(owner_totals),
            "regions_scanned": scanned_regions,
            "refreshed_at": verify_now,
        }
