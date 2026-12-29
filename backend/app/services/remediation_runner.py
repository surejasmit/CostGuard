import logging
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.telemetry import REMEDIATIONS_TOTAL
from app.models.attribution import ResourceAttribution
from app.models.aws_account import AWSAccount
from app.models.finding import Finding, FindingStatus
from app.models.remediation_job import RemediationJob, RemediationStatus
from app.models.remediation_policy import RemediationPolicy
from app.policy.engine import DecisionOutcome, PolicyDecision, PolicyEngine
from app.remediators import GuardrailViolationError, RemediationContext, get_remediator
from app.scanners.base import ScanContext
from app.services.audit import record_audit_event
from app.services.aws_sts import AwsStsService, _map_sts_client_error
from app.services.cloudtrail_attribution import CloudTrailAttributionLookup
from app.services.entitlements import Feature, has_feature
from app.services.iac_detection import (
    format_iac_block_reason,
    merge_iac_into_evidence,
    resolve_finding_iac,
)
from app.services.kms import KmsEncryptionService
from app.services.notifications import NotificationService
from app.services.sqs_queue import SqsQueueService

logger = logging.getLogger(__name__)


class RemediationRunnerService:
    """Evaluates policy decisions and executes/rolls back guarded AWS remediations."""

    def __init__(
        self,
        kms: KmsEncryptionService,
        sts: AwsStsService,
        policy_engine: PolicyEngine | None = None,
        sqs: SqsQueueService | None = None,
        notifications: NotificationService | None = None,
    ) -> None:
        self._kms = kms
        self._sts = sts
        self._policy = policy_engine or PolicyEngine()
        self._sqs = sqs
        self._notifications = notifications

    def dry_run_finding(
        self,
        db: Session,
        *,
        finding: Finding,
        account: AWSAccount,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        policy = db.scalar(
            select(RemediationPolicy).where(
                RemediationPolicy.org_id == finding.org_id,
                RemediationPolicy.action_type == finding.recommended_action,
            )
        )
        decision = self._policy.evaluate_finding(
            finding,
            policy,
            has_remediation_role=account.remediation_role_arn_encrypted is not None,
            now=now,
        )
        remediator = get_remediator(finding.recommended_action)
        plan = remediator.dry_run_plan(finding)
        iac_info = resolve_finding_iac(finding.tags, finding.evidence)
        if iac_info and iac_info.get("managed"):
            plan = {
                **plan,
                "blocked_by_iac": True,
                "iac_details": iac_info,
                "steps": [
                    format_iac_block_reason(iac_info),
                    "After updating your IaC (.tf / template) and applying, Cloudora marks this finding Resolved on the next scan.",
                ],
            }
        return {
            "finding_id": str(finding.id),
            "dry_run": True,
            "policy_decision": {
                "outcome": decision.outcome.value,
                "policy_mode": decision.policy_mode.value,
                "reason": decision.reason,
                "guardrails": decision.guardrails,
            },
            "execution_plan": plan,
        }

    def evaluate_account_findings(
        self,
        db: Session,
        *,
        account: AWSAccount,
        actor_user_id: uuid.UUID | None,
        execute_auto: bool = True,
        async_dispatch: bool = False,
        now: datetime | None = None,
    ) -> list[dict[str, Any]]:
        eval_now = now or datetime.now(UTC)
        allow_queue = has_feature(db, account.org_id, Feature.APPROVAL_QUEUE)
        allow_auto = allow_queue and has_feature(db, account.org_id, Feature.AUTO_MODE)
        allow_owner_scope = has_feature(db, account.org_id, Feature.OWNER_SCOPED_POLICIES)
        if not allow_queue:
            execute_auto = False

        policies = {
            p.action_type: p
            for p in db.scalars(
                select(RemediationPolicy).where(RemediationPolicy.org_id == account.org_id)
            )
        }
        open_findings = list(
            db.scalars(
                select(Finding)
                .where(
                    Finding.aws_account_id == account.id,
                    Finding.status == FindingStatus.OPEN,
                )
                .order_by(Finding.estimated_monthly_savings_usd.desc())
            )
        )

        active_finding_ids = set(
            db.scalars(
                select(RemediationJob.finding_id).where(
                    RemediationJob.aws_account_id == account.id,
                    RemediationJob.status.in_(
                        [
                            RemediationStatus.PENDING_APPROVAL,
                            RemediationStatus.APPROVED,
                            RemediationStatus.QUEUED,
                            RemediationStatus.RUNNING,
                        ]
                    ),
                )
            )
        )

        run_actions_used = 0
        run_savings_used = Decimal("0.00")
        results: list[dict[str, Any]] = []
        auto_jobs: list[RemediationJob] = []

        attr_rows = list(
            db.scalars(
                select(ResourceAttribution).where(ResourceAttribution.account_id == account.id)
            )
        )
        owner_by_exact = {(r.resource_type, r.region, r.resource_id): r.owner for r in attr_rows}
        owner_by_id_reg = {(r.region, r.resource_id): r.owner for r in attr_rows}

        for finding in open_findings:
            policy = policies.get(finding.recommended_action)
            attributed_owner = owner_by_exact.get(
                (finding.resource_type, finding.region, finding.resource_id)
            ) or owner_by_id_reg.get((finding.region, finding.resource_id))
            decision: PolicyDecision = self._policy.evaluate_finding(
                finding,
                policy,
                owner=attributed_owner if allow_owner_scope else None,
                has_remediation_role=account.remediation_role_arn_encrypted is not None,
                run_actions_used=run_actions_used,
                run_savings_used=run_savings_used,
                now=eval_now,
            )

            record_audit_event(
                db,
                org_id=account.org_id,
                actor_user_id=actor_user_id,
                action="policy.evaluated",
                target_type="finding",
                target_id=str(finding.id),
                details={
                    "outcome": decision.outcome.value,
                    "policy_mode": decision.policy_mode.value,
                    "reason": decision.reason,
                    "guardrails": decision.guardrails,
                },
            )

            job_id: str | None = None
            effective_outcome = decision.outcome
            if effective_outcome == DecisionOutcome.AUTO_REMEDIATE and not allow_auto:
                effective_outcome = (
                    DecisionOutcome.NEEDS_APPROVAL if allow_queue else DecisionOutcome.NOTIFY
                )
            elif effective_outcome == DecisionOutcome.NEEDS_APPROVAL and not allow_queue:
                effective_outcome = DecisionOutcome.NOTIFY

            if finding.id not in active_finding_ids and effective_outcome in {
                DecisionOutcome.NEEDS_APPROVAL,
                DecisionOutcome.AUTO_REMEDIATE,
            }:
                idem_key = f"remediate:{finding.id}:{finding.last_scan_id or uuid.uuid4()}"
                is_auto = effective_outcome == DecisionOutcome.AUTO_REMEDIATE
                job = RemediationJob(
                    org_id=account.org_id,
                    aws_account_id=account.id,
                    finding_id=finding.id,
                    action_type=finding.recommended_action,
                    idempotency_key=idem_key,
                    status=(
                        RemediationStatus.QUEUED
                        if (is_auto and async_dispatch)
                        else RemediationStatus.APPROVED
                        if is_auto
                        else RemediationStatus.PENDING_APPROVAL
                    ),
                    requested_by_user_id=actor_user_id,
                    approved_at=eval_now if is_auto else None,
                    decision_reason=decision.reason,
                )
                db.add(job)
                db.flush()
                active_finding_ids.add(finding.id)
                job_id = str(job.id)

                if is_auto:
                    run_actions_used += 1
                    run_savings_used += finding.estimated_monthly_savings_usd
                    auto_jobs.append(job)
                    should_notify_owner = (
                        policy.notify_owner_before_auto if policy is not None else True
                    )
                    if self._notifications is not None and should_notify_owner and attributed_owner:
                        settings = get_settings()
                        self._notifications.notify_org(
                            db,
                            org_id=account.org_id,
                            event_kind="owner_pre_action",
                            subject=(
                                f"CostGuard Pre-Action Notice: {finding.recommended_action} "
                                f"for {attributed_owner}"
                            ),
                            text=(
                                f"Notice to {attributed_owner}: CostGuard is executing automatic "
                                f"remediation '{finding.recommended_action}' on your resource "
                                f"{finding.resource_id} ({finding.region}), saving "
                                f"${float(finding.estimated_monthly_savings_usd):.2f}/mo."
                            ),
                            action_url=f"{settings.FRONTEND_BASE_URL}/owners",
                            action_label="Review Owner Resources",
                        )
                        record_audit_event(
                            db,
                            org_id=account.org_id,
                            actor_user_id=actor_user_id,
                            action="remediation.owner_notified",
                            target_type="finding",
                            target_id=str(finding.id),
                            details={
                                "owner": attributed_owner,
                                "resource_id": finding.resource_id,
                                "action_type": finding.recommended_action,
                            },
                        )
                elif self._notifications is not None:
                    settings = get_settings()
                    self._notifications.notify_org(
                        db,
                        org_id=account.org_id,
                        event_kind="approval_request",
                        subject=f"CostGuard Approval Needed: {finding.recommended_action}",
                        text=(
                            f"Resource {finding.resource_id} ({finding.region}) — "
                            f"${float(finding.estimated_monthly_savings_usd):.2f}/mo savings."
                        ),
                        action_url=f"{settings.FRONTEND_BASE_URL}/findings?approve={job.id}",
                        action_label="Review & Approve",
                    )

            results.append(
                {
                    "finding_id": str(finding.id),
                    "resource_id": finding.resource_id,
                    "action_type": finding.recommended_action,
                    "outcome": decision.outcome.value,
                    "reason": decision.reason,
                    "remediation_job_id": job_id,
                }
            )

        db.commit()

        if execute_auto:
            for job in auto_jobs:
                if async_dispatch and self._sqs is not None:
                    self._sqs.publish_remediation_job(
                        remediation_job_id=job.id,
                        org_id=job.org_id,
                        aws_account_id=job.aws_account_id,
                    )
                else:
                    self.execute_job(db, job=job, actor_user_id=actor_user_id, now=eval_now)

        return results

    def _assume_remediation_context(
        self,
        account: AWSAccount,
        session_name: str,
        now: datetime,
    ) -> RemediationContext:
        if not account.remediation_role_arn_encrypted:
            raise GuardrailViolationError("Account does not have a CostGuardRemediationRole ARN")

        ctx_meta = {"org_id": str(account.org_id), "account_id": str(account.id)}
        rem_arn = self._kms.decrypt(account.remediation_role_arn_encrypted, context=ctx_meta)
        external_id = self._kms.decrypt(account.external_id_encrypted, context=ctx_meta)

        session = self._sts.assume_role_session(
            role_arn=rem_arn,
            external_id=external_id,
            session_name=session_name,
        )
        return RemediationContext(
            aws_account_id=account.aws_account_id or "000000000000",
            session=session,
            now=now,
            endpoint_url=get_settings().AWS_ENDPOINT_URL,
        )

    def _verify_not_iac_managed(
        self,
        account: AWSAccount,
        finding: Finding,
        now: datetime,
    ) -> None:
        iac_info = resolve_finding_iac(finding.tags, finding.evidence)
        if iac_info and iac_info.get("managed"):
            raise GuardrailViolationError(format_iac_block_reason(iac_info))

        ev = dict(finding.evidence or {})
        if ev.get("cloudtrail_iac_checked") or not account.role_arn_encrypted:
            return

        # Single-resource CloudTrail check catches untagged Terraform/CloudFormation resources before mutation
        try:
            ctx_meta = {"org_id": str(account.org_id), "account_id": str(account.id)}
            scan_role_arn = self._kms.decrypt(account.role_arn_encrypted, context=ctx_meta)
            external_id = self._kms.decrypt(account.external_id_encrypted, context=ctx_meta)
            scan_session = self._sts.assume_role_session(
                role_arn=scan_role_arn,
                external_id=external_id,
                session_name=f"cg-iac-{str(finding.id)[:8]}",
            )
            scan_ctx = ScanContext(
                aws_account_id=account.aws_account_id or "000000000000",
                session=scan_session,
                pricing=None,  # type: ignore[arg-type]
                now=now,
                endpoint_url=get_settings().AWS_ENDPOINT_URL,
            )
            ct_owner, ct_owner_type, _, _, ct_evidence = CloudTrailAttributionLookup(
                min_interval_seconds=0.0
            ).lookup_creation_owner(
                scan_ctx,
                resource_id=finding.resource_id,
                resource_arn=finding.resource_arn,
                resource_type=finding.resource_type,
                region=finding.region,
                created_at=finding.first_seen_at,
                now=now,
                athena_enabled=False,
                mappings=None,
            )
            ct_iac = ct_evidence.get("iac") if isinstance(ct_evidence, dict) else None
            ev["cloudtrail_iac_checked"] = True
            if isinstance(ct_iac, dict) and ct_iac.get("managed"):
                finding.evidence = merge_iac_into_evidence(
                    ev,
                    tags=finding.tags,
                    existing_iac=ct_iac,
                    owner=ct_owner,
                    owner_type=ct_owner_type.value,
                )
                raise GuardrailViolationError(
                    format_iac_block_reason(finding.evidence["iac"])
                )
            finding.evidence = ev
        except GuardrailViolationError:
            raise
        except (ClientError, BotoCoreError, ValueError, RuntimeError):
            # Never block explicit human-approved remediation solely because CloudTrail lookup is unavailable
            return

    def execute_job(
        self,
        db: Session,
        *,
        job: RemediationJob,
        actor_user_id: uuid.UUID | None,
        now: datetime | None = None,
    ) -> RemediationJob:
        if job.status in {RemediationStatus.SUCCEEDED, RemediationStatus.ROLLED_BACK}:
            return job

        exec_now = now or datetime.now(UTC)
        account = db.get(AWSAccount, job.aws_account_id)
        finding = db.get(Finding, job.finding_id)
        if not account or not finding:
            job.status = RemediationStatus.FAILED
            job.error_message = "Associated AWS account or finding not found"
            db.commit()
            return job

        job.status = RemediationStatus.RUNNING
        db.flush()

        try:
            self._verify_not_iac_managed(account, finding, exec_now)
            rem_ctx = self._assume_remediation_context(
                account, session_name=f"cg-rem-{str(job.id)[:8]}", now=exec_now
            )
            remediator = get_remediator(job.action_type)
            result = remediator.execute(rem_ctx, finding)

            job.backup_ref = result.backup_ref
            job.result_details = result.details
            job.error_message = None
            job.status = RemediationStatus.SUCCEEDED
            job.executed_at = exec_now
            finding.status = FindingStatus.REMEDIATED
            REMEDIATIONS_TOTAL.labels(action_type=job.action_type, status="succeeded").inc()

            record_audit_event(
                db,
                org_id=job.org_id,
                actor_user_id=actor_user_id,
                action="remediation.succeeded",
                target_type="remediation_job",
                target_id=str(job.id),
                status="success",
                details={
                    "finding_id": str(finding.id),
                    "resource_id": finding.resource_id,
                    "action_type": job.action_type,
                    "backup_ref": result.backup_ref,
                    "result": result.details,
                },
            )
            if self._notifications is not None:
                self._notifications.notify_org(
                    db,
                    org_id=job.org_id,
                    event_kind="action_result",
                    subject=f"CostGuard Remediation Succeeded: {job.action_type}",
                    text=f"Successfully remediated {finding.resource_id} ({finding.region}).",
                )
        except (GuardrailViolationError, ValueError) as exc:
            job.status = RemediationStatus.FAILED
            job.error_message = str(exc)
            record_audit_event(
                db,
                org_id=job.org_id,
                actor_user_id=actor_user_id,
                action="remediation.failed",
                target_type="remediation_job",
                target_id=str(job.id),
                status="failed",
                details={"error": str(exc), "resource_id": finding.resource_id},
            )
            if self._notifications is not None:
                self._notifications.notify_org(
                    db,
                    org_id=job.org_id,
                    event_kind="failure",
                    subject=f"CostGuard Remediation Failed: {job.action_type}",
                    text=f"Remediation failed for {finding.resource_id}: {exc}",
                )
        except ClientError as exc:
            err = _map_sts_client_error(exc, "CostGuardRemediationRole")
            job.status = RemediationStatus.FAILED
            job.error_message = err
            record_audit_event(
                db,
                org_id=job.org_id,
                actor_user_id=actor_user_id,
                action="remediation.failed",
                target_type="remediation_job",
                target_id=str(job.id),
                status="failed",
                details={"error": err, "resource_id": finding.resource_id},
            )
            if self._notifications is not None:
                self._notifications.notify_org(
                    db,
                    org_id=job.org_id,
                    event_kind="failure",
                    subject=f"CostGuard Remediation Failed: {job.action_type}",
                    text=f"Remediation failed for {finding.resource_id}: {err}",
                )
        except BotoCoreError as exc:
            err = f"AWS transport error: {type(exc).__name__}"
            job.status = RemediationStatus.FAILED
            job.error_message = err

        db.commit()
        db.refresh(job)
        return job

    def rollback_job(
        self,
        db: Session,
        *,
        job: RemediationJob,
        actor_user_id: uuid.UUID,
        now: datetime | None = None,
    ) -> RemediationJob:
        if job.status != RemediationStatus.SUCCEEDED:
            raise ValueError("Only succeeded remediation jobs can be rolled back")

        remediator = get_remediator(job.action_type)
        if not remediator.supports_rollback:
            raise NotImplementedError(f"Rollback is not supported for '{job.action_type}'")

        account = db.get(AWSAccount, job.aws_account_id)
        finding = db.get(Finding, job.finding_id)
        if not account or not finding:
            raise ValueError("Associated AWS account or finding not found")

        rb_now = now or datetime.now(UTC)
        rem_ctx = self._assume_remediation_context(
            account, session_name=f"cg-rb-{str(job.id)[:8]}", now=rb_now
        )
        rb_details = remediator.rollback(rem_ctx, job, finding)

        job.status = RemediationStatus.ROLLED_BACK
        job.rolled_back_at = rb_now
        job.rolled_back_by_user_id = actor_user_id
        job.result_details = {**job.result_details, "rollback": rb_details}
        finding.status = FindingStatus.OPEN

        record_audit_event(
            db,
            org_id=job.org_id,
            actor_user_id=actor_user_id,
            action="remediation.rolled_back",
            target_type="remediation_job",
            target_id=str(job.id),
            status="success",
            details={"finding_id": str(finding.id), "rollback": rb_details},
        )
        db.commit()
        db.refresh(job)
        return job
