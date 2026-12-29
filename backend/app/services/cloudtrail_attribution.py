import json
import logging
import re
import threading
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import get_settings
from app.models.attribution import (
    AttributionConfidence,
    AttributionMethod,
    OwnerMapping,
    OwnerType,
)
from app.scanners.base import ScanContext, with_backoff
from app.services.iac_detection import detect_iac_from_cloudtrail_user_agent

logger = logging.getLogger(__name__)

# Creation CloudTrail event names mapped by CostGuard inventoried resource_type
CREATION_EVENT_NAMES_BY_TYPE: dict[str, tuple[str, ...]] = {
    "ec2_instance": ("RunInstances",),
    "ebs_volume": ("CreateVolume",),
    "elastic_ip": ("AllocateAddress",),
    "ebs_snapshot": ("CreateSnapshot",),
    "ami": ("CreateImage",),
    "load_balancer": ("CreateLoadBalancer",),
    "nat_gateway": ("CreateNatGateway",),
    "rds_instance": ("CreateDBInstance",),
    "s3_bucket": ("CreateBucket",),
}

CLOUDTRAIL_LOOKBACK_DAYS = 90
_SAFE_RESOURCE_ID_RE = re.compile(r"^[A-Za-z0-9_.:/@-]+$")
_SAFE_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _throttle_interval(
    last_call_ts: dict[str, float], lock: threading.Lock, region: str, min_interval: float
) -> None:
    """Enforce minimum spacing between AWS CloudTrail LookupEvents requests per region."""
    if min_interval <= 0:
        return
    with lock:
        now = time.monotonic()
        prev = last_call_ts.get(region, 0.0)
        wait = (prev + min_interval) - now
        if wait > 0:
            time.sleep(wait)
        last_call_ts[region] = time.monotonic()


def parse_cloudtrail_user_identity(identity: dict[str, Any] | None) -> tuple[str, OwnerType, str]:
    """Normalize `(raw_identity, owner_type, identity_type)` from CloudTrail userIdentity."""
    if not isinstance(identity, dict) or not identity:
        return "", OwnerType.UNKNOWN, "Unknown"

    id_type = str(identity.get("type") or "Unknown")
    arn = str(identity.get("arn") or "")

    if id_type == "IAMUser":
        user_name = str(identity.get("userName") or "").strip()
        if not user_name and ":user/" in arn:
            user_name = arn.split(":user/")[-1].split("/")[-1]
        if not user_name:
            user_name = str(identity.get("principalId") or "").strip()
        return user_name, OwnerType.IAM_USER, "IAMUser"

    if id_type == "AssumedRole":
        issuer_name = ""
        session_ctx = identity.get("sessionContext")
        if isinstance(session_ctx, dict):
            issuer = session_ctx.get("sessionIssuer")
            if isinstance(issuer, dict):
                issuer_name = str(issuer.get("userName") or "").strip()

        role_name = issuer_name
        session_name = ""
        if ":assumed-role/" in arn:
            tail = arn.split(":assumed-role/", 1)[1]
            parts = [p for p in tail.split("/") if p]
            if not role_name and parts:
                role_name = parts[0]
            if len(parts) >= 2:
                session_name = parts[1]
        if not session_name:
            pid = str(identity.get("principalId") or "")
            if ":" in pid:
                session_name = pid.split(":", 1)[1].strip()

        if role_name and session_name:
            return f"{role_name}/{session_name}", OwnerType.ASSUMED_ROLE, "AssumedRole"
        return (role_name or session_name or "assumed-role"), OwnerType.ASSUMED_ROLE, "AssumedRole"

    if id_type == "Root":
        return "root", OwnerType.ROOT, "Root"

    if id_type == "AWSService":
        invoked_by = str(identity.get("invokedBy") or "aws-service").strip()
        return invoked_by, OwnerType.SERVICE, "AWSService"

    if id_type in {"FederatedUser", "WebIdentityUser", "SAMLUser"}:
        name = str(identity.get("userName") or "").strip()
        if not name and arn:
            name = arn.split("/")[-1]
        return (name or id_type), OwnerType.ASSUMED_ROLE, id_type

    fallback = str(identity.get("userName") or identity.get("invokedBy") or "").strip()
    return fallback, OwnerType.UNKNOWN, id_type


def _extract_event_identity_and_agent(
    event: dict[str, Any],
) -> tuple[dict[str, Any] | None, str | None]:
    """Extract userIdentity and userAgent from a CloudTrail LookupEvents item without logging payload."""
    raw_json = event.get("CloudTrailEvent")
    if isinstance(raw_json, str) and raw_json:
        try:
            parsed = json.loads(raw_json)
            if isinstance(parsed, dict):
                identity = (
                    parsed["userIdentity"]
                    if isinstance(parsed.get("userIdentity"), dict)
                    else None
                )
                ua = parsed.get("userAgent") if isinstance(parsed.get("userAgent"), str) else None
                if identity is not None or ua is not None:
                    return identity, ua
        except ValueError:
            return None, None
    if isinstance(event.get("Username"), str) and event["Username"].strip():
        return {"type": "IAMUser", "userName": event["Username"].strip()}, None
    return None, None


def _extract_event_user_identity(event: dict[str, Any]) -> dict[str, Any] | None:
    """Extract ONLY userIdentity from a CloudTrail LookupEvents item without logging payload."""
    identity, _ = _extract_event_identity_and_agent(event)
    return identity


def _apply_owner_mapping(
    raw_identity: str,
    mappings: dict[str, OwnerMapping] | None,
) -> tuple[str, dict[str, Any]]:
    mapped = mappings.get(raw_identity.lower()) if mappings else None
    if mapped:
        extra: dict[str, Any] = {"mapped_from": mapped.raw_identity}
        if mapped.team:
            extra["team"] = mapped.team
        return mapped.display_name, extra
    return raw_identity, {}


def _is_resource_older_than_90d(created_at: datetime | None, now: datetime) -> bool:
    if created_at is None:
        return False
    ref = created_at if created_at.tzinfo else created_at.replace(tzinfo=UTC)
    return (now - ref) > timedelta(days=CLOUDTRAIL_LOOKBACK_DAYS)


def _format_event_time(val: Any) -> str | None:
    if isinstance(val, datetime):
        return (val if val.tzinfo else val.replace(tzinfo=UTC)).isoformat()
    if isinstance(val, str):
        return val
    return None


class CloudTrailAttributionLookup:
    """Rate-limit-aware CloudTrail LookupEvents (90d) + optional Athena S3 trail attribution."""

    def __init__(self, *, min_interval_seconds: float | None = None) -> None:
        settings = get_settings()
        self._min_interval = (
            settings.CLOUDTRAIL_LOOKUP_MIN_INTERVAL_SECONDS
            if min_interval_seconds is None
            else min_interval_seconds
        )
        self._lock = threading.Lock()
        self._last_call_by_region: dict[str, float] = {}

    def lookup_creation_owner(
        self,
        ctx: ScanContext,
        *,
        resource_id: str,
        resource_arn: str | None,
        resource_type: str,
        region: str,
        created_at: datetime | None,
        now: datetime,
        athena_enabled: bool = False,
        mappings: dict[str, OwnerMapping] | None = None,
    ) -> tuple[str, OwnerType, AttributionMethod, AttributionConfidence, dict[str, Any]]:
        """Resolve resource creator via CloudTrail LookupEvents (or Athena if enabled and >90d)."""
        target_events = CREATION_EVENT_NAMES_BY_TYPE.get(resource_type, ())
        if not target_events:
            return (
                "Unattributed",
                OwnerType.UNKNOWN,
                AttributionMethod.NONE,
                AttributionConfidence.NONE,
                {
                    "reason": "no tag (unsupported CloudTrail event type)",
                    "cloudtrail_checked": False,
                },
            )

        lookup_regions = [region]
        if resource_type == "s3_bucket" and region != "us-east-1":
            lookup_regions.append("us-east-1")

        cutoff = now - timedelta(days=CLOUDTRAIL_LOOKBACK_DAYS)
        lookup_values = [resource_id]
        if resource_arn and resource_type == "load_balancer" and resource_arn != resource_id:
            lookup_values.append(resource_arn)

        matched_event: dict[str, Any] | None = None
        cloudtrail_denied = False

        for query_region in lookup_regions:
            for lookup_val in lookup_values:
                event, denied = self._query_cloudtrail_region(
                    ctx,
                    region=query_region,
                    resource_value=lookup_val,
                    target_events=target_events,
                    start_time=cutoff,
                    end_time=now,
                )
                if denied:
                    cloudtrail_denied = True
                if event is not None:
                    matched_event = event
                    break
            if matched_event is not None:
                break

        if matched_event is not None:
            identity, user_agent = _extract_event_identity_and_agent(matched_event)
            iac_info = detect_iac_from_cloudtrail_user_agent(user_agent)
            raw_identity, owner_type, id_type = parse_cloudtrail_user_identity(identity)
            if raw_identity:
                resolved_owner, map_meta = _apply_owner_mapping(raw_identity, mappings)
                evidence: dict[str, Any] = {
                    "source": "cloudtrail",
                    "event_id": matched_event.get("EventId"),
                    "event_name": matched_event.get("EventName"),
                    "event_time": _format_event_time(matched_event.get("EventTime")),
                    "identity_type": id_type,
                    "raw_identity": raw_identity,
                    **map_meta,
                }
                if iac_info is not None:
                    evidence["iac"] = {**iac_info, "owner": resolved_owner}
                return (
                    resolved_owner,
                    owner_type,
                    AttributionMethod.CLOUDTRAIL,
                    AttributionConfidence.MEDIUM,
                    evidence,
                )
            if iac_info is not None:
                return (
                    "Unattributed",
                    OwnerType.UNKNOWN,
                    AttributionMethod.NONE,
                    AttributionConfidence.NONE,
                    {
                        "source": "cloudtrail",
                        "reason": "iac_detected_without_identity",
                        "cloudtrail_checked": True,
                        "iac": iac_info,
                    },
                )

        # Optional feature-flagged Athena CloudTrail S3 lookup for >90d history
        if athena_enabled:
            athena_res = self.lookup_via_athena(
                ctx,
                resource_id=resource_id,
                resource_arn=resource_arn,
                target_events=target_events,
                region=region,
                mappings=mappings,
            )
            if athena_res is not None:
                return athena_res

        if cloudtrail_denied:
            reason = "cloudtrail access denied"
        elif _is_resource_older_than_90d(created_at, now):
            reason = "event older than 90 days"
        else:
            reason = "event not found"

        return (
            "Unattributed",
            OwnerType.UNKNOWN,
            AttributionMethod.NONE,
            AttributionConfidence.NONE,
            {
                "reason": reason,
                "cloudtrail_checked": not cloudtrail_denied,
                "athena_checked": bool(athena_enabled),
            },
        )

    def _query_cloudtrail_region(
        self,
        ctx: ScanContext,
        *,
        region: str,
        resource_value: str,
        target_events: tuple[str, ...],
        start_time: datetime,
        end_time: datetime,
        max_pages: int = 20,
    ) -> tuple[dict[str, Any] | None, bool]:
        """Paginate cloudtrail:LookupEvents with rate throttling and backoff."""
        try:
            ct = ctx.client("cloudtrail", region)
        except (ClientError, BotoCoreError, NotImplementedError):
            return None, False

        next_token: str | None = None
        candidates: list[dict[str, Any]] = []

        for _ in range(max_pages):
            _throttle_interval(self._last_call_by_region, self._lock, region, self._min_interval)
            kwargs: dict[str, Any] = {
                "LookupAttributes": [
                    {"AttributeKey": "ResourceName", "AttributeValue": resource_value}
                ],
                "StartTime": start_time,
                "EndTime": end_time,
                "MaxResults": 50,
            }
            if next_token:
                kwargs["NextToken"] = next_token

            try:
                resp = with_backoff(ct.lookup_events, **kwargs)
            except ClientError as exc:
                code = exc.response.get("Error", {}).get("Code", "")
                if code in {"AccessDenied", "AccessDeniedException", "UnauthorizedOperation"}:
                    logger.debug("CloudTrail LookupEvents access denied in %s", region)
                    return None, True
                logger.warning(
                    "CloudTrail LookupEvents failed in %s for %s: %s",
                    region,
                    resource_value,
                    code or type(exc).__name__,
                )
                return None, False
            except (BotoCoreError, NotImplementedError) as exc:
                logger.warning(
                    "CloudTrail LookupEvents unavailable in %s: %s", region, type(exc).__name__
                )
                return None, False

            for ev in resp.get("Events", []):
                if ev.get("EventName") in target_events:
                    candidates.append(ev)

            next_token = resp.get("NextToken")
            if not next_token:
                break

        if not candidates:
            return None, False

        # Earliest matching creation event wins if multiple events exist
        candidates.sort(
            key=lambda e: _format_event_time(e.get("EventTime")) or "9999-12-31T23:59:59+00:00"
        )
        return candidates[0], False

    def lookup_via_athena(
        self,
        ctx: ScanContext,
        *,
        resource_id: str,
        resource_arn: str | None,
        target_events: tuple[str, ...],
        region: str,
        mappings: dict[str, OwnerMapping] | None = None,
    ) -> tuple[str, OwnerType, AttributionMethod, AttributionConfidence, dict[str, Any]] | None:
        """Query customer CloudTrail S3 logs via Athena for historical (>90 day) creation events."""
        settings = get_settings()
        db_name = settings.ATHENA_CLOUDTRAIL_DATABASE.strip()
        table_name = settings.ATHENA_CLOUDTRAIL_TABLE.strip()
        output_loc = settings.ATHENA_OUTPUT_LOCATION.strip()
        if not (db_name and table_name and output_loc):
            return None

        if not _SAFE_RESOURCE_ID_RE.match(resource_id):
            return None
        if not (_SAFE_IDENTIFIER_RE.match(db_name) and _SAFE_IDENTIFIER_RE.match(table_name)):
            return None

        valid_events = [e for e in target_events if _SAFE_IDENTIFIER_RE.match(e)]
        if not valid_events:
            return None

        target_token = (
            resource_arn
            if (resource_arn and _SAFE_RESOURCE_ID_RE.match(resource_arn))
            else resource_id
        )
        placeholders = ", ".join("?" for _ in valid_events)
        # Identifiers validated via regex; predicates parameterized via ExecutionParameters
        from_clause = f"FROM {db_name}.{table_name} "  # noqa: S608
        where_clause = f"WHERE eventname IN ({placeholders}) "  # noqa: S608
        sql = (
            "SELECT eventid, eventtime, eventname, "
            "useridentity.type, useridentity.username, useridentity.arn, "
            "useridentity.invokedby, useridentity.sessioncontext.sessionissuer.username "
            + from_clause
            + where_clause
            + "AND (responseelements LIKE ? OR requestparameters LIKE ?) "
            + "ORDER BY eventtime ASC LIMIT 1"
        )

        try:
            athena = ctx.client("athena", region)
            start = with_backoff(
                athena.start_query_execution,
                QueryString=sql,
                ExecutionParameters=[*valid_events, f"%{resource_id}%", f"%{target_token}%"],
                QueryExecutionContext={"Database": db_name},
                ResultConfiguration={"OutputLocation": output_loc},
            )
            qid = start["QueryExecutionId"]

            state = "QUEUED"
            for _ in range(30):
                status_resp = with_backoff(athena.get_query_execution, QueryExecutionId=qid)
                state = status_resp["QueryExecution"]["Status"]["State"]
                if state in {"SUCCEEDED", "FAILED", "CANCELLED"}:
                    break
                time.sleep(0.5)
            if state != "SUCCEEDED":
                return None

            rows = (
                with_backoff(athena.get_query_results, QueryExecutionId=qid)
                .get("ResultSet", {})
                .get("Rows", [])
            )
            if len(rows) < 2:
                return None
            vals = [col.get("VarCharValue", "") for col in rows[1].get("Data", [])]
            if len(vals) < 8:
                return None

            event_id, event_time, event_name, id_type, uname, uarn, invoked_by, issuer_name = vals[
                :8
            ]
            identity: dict[str, Any] = {
                "type": id_type,
                "userName": uname,
                "arn": uarn,
                "invokedBy": invoked_by,
                "sessionContext": {"sessionIssuer": {"userName": issuer_name}},
            }
            raw_identity, owner_type, parsed_id_type = parse_cloudtrail_user_identity(identity)
            if not raw_identity:
                return None
            resolved_owner, map_meta = _apply_owner_mapping(raw_identity, mappings)
            return (
                resolved_owner,
                owner_type,
                AttributionMethod.CLOUDTRAIL,
                AttributionConfidence.MEDIUM,
                {
                    "source": "athena",
                    "event_id": event_id,
                    "event_name": event_name,
                    "event_time": event_time,
                    "identity_type": parsed_id_type,
                    "raw_identity": raw_identity,
                    "athena_query_id": qid,
                    **map_meta,
                },
            )
        except (ClientError, BotoCoreError, KeyError, IndexError) as exc:
            logger.debug("Athena historical CloudTrail lookup skipped: %s", type(exc).__name__)
            return None
