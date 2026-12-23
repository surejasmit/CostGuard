import logging
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.telemetry import (
    FINDINGS_DISCOVERED_TOTAL,
    MONTHLY_SAVINGS_FOUND_USD,
    SCAN_DURATION_SECONDS,
    SCAN_JOBS_TOTAL,
)
from app.models.aws_account import AccountStatus, AWSAccount
from app.models.finding import Finding, FindingStatus
from app.models.scan_job import ScanJob, ScanStatus, ScanTrigger
from app.scanners.base import BaseScanner, ScanContext, ScannedFinding
from app.scanners.registry import get_registered_scanners, run_scanners_parallel
from app.services.audit import record_audit_event
from app.services.aws_sts import AwsStsService, _map_sts_client_error
from app.services.cache import invalidate_org_cache
from app.services.kms import KmsEncryptionService
from app.services.notifications import NotificationService
from app.services.pricing import PricingService
from app.services.sqs_queue import SqsQueueService

logger = logging.getLogger(__name__)


class ScanRunnerService:
    """Orchestrates cross-account multi-region waste scans and persists findings."""

    def __init__(
        self,
        kms: KmsEncryptionService,
        sts: AwsStsService,
        pricing: PricingService,
        scanners: list[BaseScanner] | None = None,
        notifications: NotificationService | None = None,
        sqs: SqsQueueService | None = None,
    ) -> None:
        self._kms = kms
        self._sts = sts
        self._pricing = pricing
        self._scanners = scanners
        self._notifications = notifications
        self._sqs = sqs

    def run_scan(
        self,
        db: Session,
        *,
        account: AWSAccount,
        actor_user_id: uuid.UUID | None,
        trigger: ScanTrigger = ScanTrigger.MANUAL,
        regions: list[str] | None = None,
        now: datetime | None = None,
    ) -> ScanJob:
        if not account.role_arn_encrypted or account.status == AccountStatus.PENDING:
            raise ValueError("AWS account must be connected before scanning")

        scan_now = now or datetime.now(UTC)
        job = ScanJob(
            org_id=account.org_id,
            aws_account_id=account.id,
            triggered_by_user_id=actor_user_id,
            trigger=trigger,
            status=ScanStatus.PENDING,
        )
        db.add(job)
        db.flush()

        return self.execute_job(
            db,
            job=job,
            account=account,
            actor_user_id=actor_user_id,
            regions=regions,
            now=scan_now,
        )

    def execute_job(
        self,
        db: Session,
        *,
        job: ScanJob,
        account: AWSAccount,
        actor_user_id: uuid.UUID | None = None,
        regions: list[str] | None = None,
        now: datetime | None = None,
    ) -> ScanJob:
        scan_now = now or datetime.now(UTC)
        job.status = ScanStatus.RUNNING
        job.started_at = scan_now
        db.commit()

        ctx_meta = {"org_id": str(account.org_id), "account_id": str(account.id)}
        role_arn = self._kms.decrypt(account.role_arn_encrypted, context=ctx_meta)
        external_id = self._kms.decrypt(account.external_id_encrypted, context=ctx_meta)

        try:
            session = self._sts.assume_role_session(
                role_arn=role_arn,
                external_id=external_id,
                session_name=f"cg-scan-{str(job.id)[:8]}",
            )
        except ClientError as exc:
            err_msg = _map_sts_client_error(exc, role_arn)
            return self._fail_scan(db, job, account, actor_user_id, err_msg)
        except BotoCoreError as exc:
            err_msg = f"STS transport error: {type(exc).__name__}"
            return self._fail_scan(db, job, account, actor_user_id, err_msg)

        scanners = self._scanners if self._scanners is not None else get_registered_scanners()
        settings = get_settings()
        scan_ctx = ScanContext(
            aws_account_id=account.aws_account_id or "000000000000",
            session=session,
            pricing=self._pricing,
            now=scan_now,
            endpoint_url=settings.AWS_ENDPOINT_URL,
        )

        scanned_findings, regions_scanned, region_errors = run_scanners_parallel(
            scan_ctx,
            scanners=scanners,
            regions=regions,
        )

        seen_keys = self._upsert_findings(
            db,
            account=account,
            job=job,
            scanned_findings=scanned_findings,
            scan_now=scan_now,
        )

        self._resolve_missing_findings(
            db,
            account=account,
            scanners=scanners,
            regions_scanned=regions_scanned,
            region_errors=region_errors,
            seen_keys=seen_keys,
        )

        total_savings = sum(
            (f.estimated_monthly_savings_usd for f in scanned_findings),
            Decimal("0.00"),
        )
        job.regions_scanned = regions_scanned
        job.region_errors = region_errors
        job.findings_count = len(scanned_findings)
        job.total_monthly_savings_usd = total_savings
        job.completed_at = datetime.now(UTC)
        job.status = ScanStatus.PARTIAL if region_errors else ScanStatus.COMPLETED

        duration_s = max(0.0, (job.completed_at - scan_now).total_seconds())
        SCAN_DURATION_SECONDS.labels(status=job.status.value).observe(duration_s)
        SCAN_JOBS_TOTAL.labels(trigger=job.trigger.value, status=job.status.value).inc()
        MONTHLY_SAVINGS_FOUND_USD.labels(aws_account_id=str(account.id)).set(float(total_savings))
        for sf in scanned_findings:
            FINDINGS_DISCOVERED_TOTAL.labels(resource_type=sf.resource_type).inc()

        record_audit_event(
            db,
            org_id=account.org_id,
            actor_user_id=actor_user_id,
            action="scan.completed",
            target_type="scan_job",
            target_id=str(job.id),
            status="partial" if region_errors else "success",
            details={
                "aws_account_id": str(account.id),
                "findings_count": job.findings_count,
                "total_monthly_savings_usd": float(total_savings),
                "regions_scanned": regions_scanned,
                "region_errors": region_errors,
            },
        )
        if self._notifications is not None:
            settings = get_settings()
            self._notifications.notify_org(
                db,
                org_id=account.org_id,
                event_kind="scan_summary",
                subject=f"CostGuard Scan Completed: {account.name}",
                text=(
                    f"Account {account.name} ({account.aws_account_id}): "
                    f"{job.findings_count} findings, "
                    f"${float(total_savings):.2f}/mo estimated waste across "
                    f"{len(regions_scanned)} region(s)."
                ),
                action_url=f"{settings.FRONTEND_BASE_URL}/findings",
                action_label="View Findings",
            )
        db.commit()
        db.refresh(job)
        invalidate_org_cache(account.org_id)
        if self._sqs is not None and get_settings().ATTRIBUTION_ASYNC_ENABLED:
            try:
                self._sqs.publish_attribution_job(
                    org_id=account.org_id,
                    aws_account_id=account.id,
                    regions=job.regions_scanned or None,
                    actor_user_id=actor_user_id,
                    scan_job_id=job.id,
                )
            except Exception as exc:
                logger.warning(
                    "Post-scan attribution enqueue skipped for scan %s: %s",
                    job.id,
                    type(exc).__name__,
                )
        return job

    def _fail_scan(
        self,
        db: Session,
        job: ScanJob,
        account: AWSAccount,
        actor_user_id: uuid.UUID | None,
        error_message: str,
    ) -> ScanJob:
        job.status = ScanStatus.FAILED
        job.error_message = error_message
        job.completed_at = datetime.now(UTC)
        account.status = AccountStatus.ERROR
        account.last_error = error_message

        record_audit_event(
            db,
            org_id=account.org_id,
            actor_user_id=actor_user_id,
            action="scan.failed",
            target_type="scan_job",
            target_id=str(job.id),
            status="failed",
            details={"aws_account_id": str(account.id), "error": error_message},
        )
        if self._notifications is not None:
            settings = get_settings()
            self._notifications.notify_org(
                db,
                org_id=account.org_id,
                event_kind="failure",
                subject=f"CostGuard Scan Failed: {account.name}",
                text=f"Scan {job.id} failed: {error_message}",
                action_url=f"{settings.FRONTEND_BASE_URL}/accounts",
                action_label="Check Account",
            )
        db.commit()
        db.refresh(job)
        invalidate_org_cache(account.org_id)
        if self._sqs is not None and get_settings().ATTRIBUTION_ASYNC_ENABLED:
            try:
                self._sqs.publish_attribution_job(
                    org_id=account.org_id,
                    aws_account_id=account.id,
                    regions=job.regions_scanned or None,
                    actor_user_id=actor_user_id,
                    scan_job_id=job.id,
                )
            except Exception as exc:
                logger.warning(
                    "Post-scan attribution enqueue skipped for scan %s: %s",
                    job.id,
                    type(exc).__name__,
                )
        return job

    def _upsert_findings(
        self,
        db: Session,
        *,
        account: AWSAccount,
        job: ScanJob,
        scanned_findings: list[ScannedFinding],
        scan_now: datetime,
    ) -> set[tuple[str, str, str]]:
        existing_rows = list(
            db.scalars(select(Finding).where(Finding.aws_account_id == account.id))
        )
        existing_by_key = {
            (row.resource_type, row.region, row.resource_id): row for row in existing_rows
        }
        seen_keys: set[tuple[str, str, str]] = set()

        for sf in scanned_findings:
            key = (sf.resource_type, sf.region, sf.resource_id)
            seen_keys.add(key)
            existing = existing_by_key.get(key)
            if existing:
                existing.last_scan_id = job.id
                existing.resource_arn = sf.resource_arn
                existing.reason = sf.reason
                existing.evidence = sf.evidence
                existing.tags = sf.tags
                existing.estimated_monthly_savings_usd = sf.estimated_monthly_savings_usd
                existing.risk_level = sf.risk_level
                existing.recommended_action = sf.recommended_action
                existing.last_seen_at = scan_now
                if existing.status in {FindingStatus.RESOLVED, FindingStatus.REMEDIATED}:
                    existing.status = FindingStatus.OPEN
                    existing.consecutive_scans = 1
                else:
                    existing.consecutive_scans += 1
            else:
                db.add(
                    Finding(
                        org_id=account.org_id,
                        aws_account_id=account.id,
                        last_scan_id=job.id,
                        resource_id=sf.resource_id,
                        resource_arn=sf.resource_arn,
                        region=sf.region,
                        resource_type=sf.resource_type,
                        reason=sf.reason,
                        evidence=sf.evidence,
                        tags=sf.tags,
                        estimated_monthly_savings_usd=sf.estimated_monthly_savings_usd,
                        risk_level=sf.risk_level,
                        recommended_action=sf.recommended_action,
                        status=FindingStatus.OPEN,
                        consecutive_scans=1,
                        first_seen_at=scan_now,
                        last_seen_at=scan_now,
                    )
                )
        return seen_keys

    def _resolve_missing_findings(
        self,
        db: Session,
        *,
        account: AWSAccount,
        scanners: list[BaseScanner],
        regions_scanned: list[str],
        region_errors: dict[str, str],
        seen_keys: set[tuple[str, str, str]],
    ) -> None:
        scanned_types = {rt for s in scanners for rt in s.resource_types}
        healthy_regions = set(regions_scanned) - set(region_errors.keys())
        if not healthy_regions or not scanned_types:
            return

        open_rows = list(
            db.scalars(
                select(Finding).where(
                    Finding.aws_account_id == account.id,
                    Finding.status == FindingStatus.OPEN,
                    Finding.resource_type.in_(scanned_types),
                    Finding.region.in_(healthy_regions),
                )
            )
        )
        for row in open_rows:
            if (row.resource_type, row.region, row.resource_id) not in seen_keys:
                row.status = FindingStatus.RESOLVED
