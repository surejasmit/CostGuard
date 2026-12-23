import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from botocore.exceptions import BotoCoreError, ClientError

from app.scanners.base import BaseScanner, ScanContext, ScannedFinding, with_backoff
from app.scanners.ebs_volumes import UnattachedEbsVolumesScanner
from app.scanners.ec2_idle import IdleEc2InstancesScanner
from app.scanners.elastic_ips import UnassociatedElasticIpsScanner
from app.scanners.load_balancers import IdleLoadBalancersScanner
from app.scanners.nat_gateways import LowTrafficNatGatewaysScanner
from app.scanners.rds_underutilized import UnderutilizedRdsScanner
from app.scanners.s3_waste import S3WasteScanner
from app.scanners.snapshots_amis import SnapshotsAndAmisScanner
from app.scanners.stopped_resources import StoppedEc2BillingScanner
from app.scanners.untagged_resources import UntaggedResourcesScanner

logger = logging.getLogger(__name__)


def get_registered_scanners() -> list[BaseScanner]:
    """Return all enabled scanner plugins."""
    return [
        UnattachedEbsVolumesScanner(),
        IdleEc2InstancesScanner(),
        UnassociatedElasticIpsScanner(),
        SnapshotsAndAmisScanner(),
        IdleLoadBalancersScanner(),
        UnderutilizedRdsScanner(),
        StoppedEc2BillingScanner(),
        S3WasteScanner(),
        LowTrafficNatGatewaysScanner(),
        UntaggedResourcesScanner(),
    ]


def list_enabled_regions(ctx: ScanContext, bootstrap_region: str = "us-east-1") -> list[str]:
    ec2 = ctx.client("ec2", bootstrap_region)
    resp = with_backoff(ec2.describe_regions, AllRegions=False)
    return sorted(r["RegionName"] for r in resp.get("Regions", []) if "RegionName" in r)


def _scan_single_region(
    scanners: list[BaseScanner],
    ctx: ScanContext,
    region: str,
) -> tuple[str, list[ScannedFinding], str | None]:
    region_findings: list[ScannedFinding] = []
    errors: list[str] = []
    for scanner in scanners:
        try:
            region_findings.extend(scanner.scan_region(ctx, region))
        except (ClientError, BotoCoreError) as exc:
            msg = f"{scanner.name}: {type(exc).__name__}"
            logger.warning("Scanner error in %s (%s)", region, msg)
            errors.append(msg)
    return region, region_findings, "; ".join(errors) if errors else None


def run_scanners_parallel(
    ctx: ScanContext,
    scanners: list[BaseScanner] | None = None,
    regions: list[str] | None = None,
    max_workers: int = 8,
) -> tuple[list[ScannedFinding], list[str], dict[str, str]]:
    """Run global scanners once and regional scanners across target AWS regions in parallel."""
    active_scanners = scanners if scanners is not None else get_registered_scanners()
    target_regions = regions if regions is not None else list_enabled_regions(ctx)

    all_findings: list[ScannedFinding] = []
    region_errors: dict[str, str] = {}

    if not target_regions:
        return all_findings, [], region_errors

    global_scanners = [s for s in active_scanners if s.is_global]
    regional_scanners = [s for s in active_scanners if not s.is_global]

    if global_scanners:
        bootstrap = "us-east-1" if "us-east-1" in target_regions else target_regions[0]
        _, g_findings, g_err = _scan_single_region(global_scanners, ctx, bootstrap)
        all_findings.extend(g_findings)
        if g_err:
            region_errors[bootstrap] = g_err

    if regional_scanners:
        worker_count = min(max_workers, len(target_regions))
        with ThreadPoolExecutor(max_workers=worker_count) as pool:
            futures = {
                pool.submit(_scan_single_region, regional_scanners, ctx, region): region
                for region in target_regions
            }
            for fut in as_completed(futures):
                region = futures[fut]
                try:
                    _, findings, err = fut.result()
                    all_findings.extend(findings)
                    if err:
                        existing_err = region_errors.get(region)
                        region_errors[region] = f"{existing_err}; {err}" if existing_err else err
                except Exception as exc:  # pragma: no cover - defensive boundary
                    logger.exception("Unexpected error scanning region %s", region)
                    region_errors[region] = str(exc)

    return all_findings, target_regions, region_errors
