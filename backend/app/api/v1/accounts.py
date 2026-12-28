import logging
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_kms_service, get_sts_service, require_roles
from app.core.config import get_settings
from app.core.middleware import limiter
from app.core.security import generate_external_id
from app.db.session import get_db
from app.models.attribution import (
    AttributionConfidence,
    AttributionMethod,
    OwnerCostDaily,
    OwnerType,
    ResourceAttribution,
)
from app.models.aws_account import AccountStatus, AWSAccount
from app.models.finding import Finding, FindingStatus, RiskLevel
from app.models.organization import Organization
from app.models.scan_job import ScanJob, ScanStatus, ScanTrigger
from app.models.user import User, UserRole
from app.schemas.accounts import (
    AccountResponse,
    AttachRemediationRoleRequest,
    ConnectAccountRequest,
    OnboardingInitRequest,
    OnboardingInitResponse,
    RemediationSetupResponse,
    VerifyAccountResponse,
)
from app.services.audit import record_audit_event
from app.services.aws_sts import (
    AwsStsService,
    build_launch_stack_url,
    extract_account_id_from_arn,
)
from app.services.cache import api_cache, invalidate_org_cache
from app.services.entitlements import (
    SAMPLE_ACCOUNT_NAME,
    SAMPLE_AWS_ACCOUNT_ID,
    check_account_limit,
)
from app.services.kms import KmsEncryptionService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/accounts", tags=["accounts"])


def _kms_context(org_id: uuid.UUID, account_id: uuid.UUID) -> dict[str, str]:
    return {"org_id": str(org_id), "account_id": str(account_id)}


def _to_account_response(account: AWSAccount, kms: KmsEncryptionService) -> AccountResponse:
    role_arn: str | None = None
    if account.role_arn_encrypted:
        try:
            role_arn = kms.decrypt(
                account.role_arn_encrypted,
                context=_kms_context(account.org_id, account.id),
            )
        except (BotoCoreError, ClientError, ValueError) as exc:
            logger.warning("KMS decrypt skipped for account %s: %s", account.id, exc)
            if "(Demo" in account.name and account.aws_account_id:
                role_arn = f"arn:aws:iam::{account.aws_account_id}:role/CostGuardScanRole"
    return AccountResponse(
        id=account.id,
        org_id=account.org_id,
        name=account.name,
        aws_account_id=account.aws_account_id,
        role_arn=role_arn,
        has_remediation_role=account.remediation_role_arn_encrypted is not None,
        status=account.status,
        last_error=account.last_error,
        last_verified_at=account.last_verified_at,
        created_at=account.created_at,
        updated_at=account.updated_at,
    )


def _get_org_account(db: Session, org_id: uuid.UUID, account_id: uuid.UUID) -> AWSAccount:
    account = db.scalar(
        select(AWSAccount).where(AWSAccount.id == account_id, AWSAccount.org_id == org_id)
    )
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AWS account not found")
    return account


def _verify_and_update_account(
    db: Session,
    *,
    account: AWSAccount,
    actor: User,
    kms: KmsEncryptionService,
    sts: AwsStsService,
    audit_action: str,
) -> VerifyAccountResponse:
    if not account.role_arn_encrypted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account does not have a scan Role ARN configured yet",
        )

    ctx = _kms_context(account.org_id, account.id)
    role_arn = kms.decrypt(account.role_arn_encrypted, context=ctx)
    external_id = kms.decrypt(account.external_id_encrypted, context=ctx)

    scan_result = sts.verify_role(
        role_arn=role_arn,
        external_id=external_id,
        session_name=f"cg-verify-{str(account.id)[:8]}",
    )

    remediation_verified: bool | None = None
    final_error = scan_result.error_message
    now = datetime.now(UTC)

    if scan_result.success and account.remediation_role_arn_encrypted:
        rem_arn = kms.decrypt(account.remediation_role_arn_encrypted, context=ctx)
        rem_result = sts.verify_role(
            role_arn=rem_arn,
            external_id=external_id,
            session_name=f"cg-rem-verify-{str(account.id)[:8]}",
        )
        remediation_verified = rem_result.success
        if not rem_result.success:
            final_error = (
                f"Scan role verified, but remediation role failed: {rem_result.error_message}"
            )

    if scan_result.success and (remediation_verified is None or remediation_verified):
        check_account_limit(
            db,
            actor.org_id,
            exclude_account_id=account.id,
            lock=True,
        )
        account.status = AccountStatus.CONNECTED
        account.aws_account_id = scan_result.assumed_account_id or account.aws_account_id
        account.last_error = None
        account.last_verified_at = now
        is_sample = (
            account.aws_account_id == SAMPLE_AWS_ACCOUNT_ID
            and account.name == SAMPLE_ACCOUNT_NAME
        )
        if not account.credit_consumed and not is_sample:
            org = db.get(Organization, actor.org_id)
            if org is not None:
                org.account_credits_used = int(org.account_credits_used or 0) + 1
            account.credit_consumed = True
        audit_status = "success"
    else:
        account.status = AccountStatus.ERROR
        account.last_error = final_error
        audit_status = "failed"

    record_audit_event(
        db,
        org_id=actor.org_id,
        actor_user_id=actor.id,
        action=audit_action,
        target_type="aws_account",
        target_id=str(account.id),
        status=audit_status,
        details={
            "aws_account_id": account.aws_account_id,
            "remediation_verified": remediation_verified,
            "error": account.last_error,
        },
    )
    db.commit()
    db.refresh(account)
    invalidate_org_cache(actor.org_id)

    return VerifyAccountResponse(
        account_id=account.id,
        status=account.status,
        aws_account_id=account.aws_account_id,
        assumed_arn=scan_result.assumed_arn if account.status == AccountStatus.CONNECTED else None,
        remediation_verified=remediation_verified,
        error_message=account.last_error,
        verified_at=account.last_verified_at,
    )


@router.post(
    "/onboarding",
    response_model=OnboardingInitResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("30/minute")
def initiate_onboarding(
    request: Request,
    payload: OnboardingInitRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    kms: KmsEncryptionService = Depends(get_kms_service),
) -> OnboardingInitResponse:
    settings = get_settings()
    check_account_limit(db, current_user.org_id, lock=True)
    account_id = uuid.uuid4()
    external_id = generate_external_id()
    encrypted_external_id = kms.encrypt(
        external_id,
        context=_kms_context(current_user.org_id, account_id),
    )

    account = AWSAccount(
        id=account_id,
        org_id=current_user.org_id,
        name=payload.name.strip(),
        external_id_encrypted=encrypted_external_id,
        status=AccountStatus.PENDING,
    )
    db.add(account)
    record_audit_event(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        action="account.onboarding_initiated",
        target_type="aws_account",
        target_id=str(account_id),
        details={"name": account.name, "enable_remediation": payload.enable_remediation},
    )
    db.commit()
    invalidate_org_cache(current_user.org_id)

    return OnboardingInitResponse(
        account_id=account_id,
        name=account.name,
        external_id=external_id,
        launch_stack_url=build_launch_stack_url(
            external_id=external_id,
            enable_remediation=payload.enable_remediation,
        ),
        template_url=settings.CFN_TEMPLATE_S3_URL,
        platform_principal_arn=settings.COSTGUARD_PLATFORM_PRINCIPAL_ARN,
        status=account.status,
    )


@router.get("/{account_id}/onboarding", response_model=OnboardingInitResponse)
def resume_onboarding(
    account_id: uuid.UUID,
    enable_remediation: bool = False,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    kms: KmsEncryptionService = Depends(get_kms_service),
) -> OnboardingInitResponse:
    """Return External ID and Launch Stack link to resume setup for an existing account."""
    account = _get_org_account(db, current_user.org_id, account_id)
    settings = get_settings()
    ctx = _kms_context(account.org_id, account.id)
    external_id = kms.decrypt(account.external_id_encrypted, context=ctx)
    return OnboardingInitResponse(
        account_id=account.id,
        name=account.name,
        external_id=external_id,
        launch_stack_url=build_launch_stack_url(
            external_id=external_id,
            enable_remediation=enable_remediation,
        ),
        template_url=settings.CFN_TEMPLATE_S3_URL,
        platform_principal_arn=settings.COSTGUARD_PLATFORM_PRINCIPAL_ARN,
        status=account.status,
    )


@router.post("/{account_id}/connect", response_model=VerifyAccountResponse)
@limiter.limit("20/minute")
def connect_account(
    request: Request,
    account_id: uuid.UUID,
    payload: ConnectAccountRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    kms: KmsEncryptionService = Depends(get_kms_service),
    sts: AwsStsService = Depends(get_sts_service),
) -> VerifyAccountResponse:
    account = _get_org_account(db, current_user.org_id, account_id)

    scan_aws_acct_id = extract_account_id_from_arn(payload.role_arn)
    if payload.remediation_role_arn:
        rem_aws_acct_id = extract_account_id_from_arn(payload.remediation_role_arn)
        if rem_aws_acct_id != scan_aws_acct_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Scan role and remediation role must belong to the same AWS account ID",
            )

    ctx = _kms_context(account.org_id, account.id)
    account.aws_account_id = scan_aws_acct_id
    account.role_arn_encrypted = kms.encrypt(payload.role_arn, context=ctx)
    account.remediation_role_arn_encrypted = (
        kms.encrypt(payload.remediation_role_arn, context=ctx)
        if payload.remediation_role_arn
        else None
    )
    if payload.name:
        account.name = payload.name.strip()

    return _verify_and_update_account(
        db,
        account=account,
        actor=current_user,
        kms=kms,
        sts=sts,
        audit_action="account.connect",
    )


@router.post("/{account_id}/verify", response_model=VerifyAccountResponse)
@limiter.limit("20/minute")
def verify_account(
    request: Request,
    account_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    kms: KmsEncryptionService = Depends(get_kms_service),
    sts: AwsStsService = Depends(get_sts_service),
) -> VerifyAccountResponse:
    account = _get_org_account(db, current_user.org_id, account_id)
    return _verify_and_update_account(
        db,
        account=account,
        actor=current_user,
        kms=kms,
        sts=sts,
        audit_action="account.verify",
    )


@router.get("/{account_id}/remediation-setup", response_model=RemediationSetupResponse)
def get_remediation_setup(
    account_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    kms: KmsEncryptionService = Depends(get_kms_service),
) -> RemediationSetupResponse:
    """Return External ID and Launch Stack link (with EnableRemediationRole=true) for an account."""
    account = _get_org_account(db, current_user.org_id, account_id)
    settings = get_settings()
    ctx = _kms_context(account.org_id, account.id)
    external_id = kms.decrypt(account.external_id_encrypted, context=ctx)
    role_arn = (
        kms.decrypt(account.role_arn_encrypted, context=ctx) if account.role_arn_encrypted else None
    )
    return RemediationSetupResponse(
        account_id=account.id,
        name=account.name,
        aws_account_id=account.aws_account_id,
        role_arn=role_arn,
        has_remediation_role=account.remediation_role_arn_encrypted is not None,
        external_id=external_id,
        launch_stack_url=build_launch_stack_url(
            external_id=external_id,
            enable_remediation=True,
        ),
        template_url=settings.CFN_TEMPLATE_S3_URL,
        platform_principal_arn=settings.COSTGUARD_PLATFORM_PRINCIPAL_ARN,
    )


@router.patch("/{account_id}/remediation-role", response_model=VerifyAccountResponse)
@limiter.limit("20/minute")
def attach_remediation_role(
    request: Request,
    account_id: uuid.UUID,
    payload: AttachRemediationRoleRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    kms: KmsEncryptionService = Depends(get_kms_service),
    sts: AwsStsService = Depends(get_sts_service),
) -> VerifyAccountResponse:
    """Verify via STS AssumeRole and attach CostGuardRemediationRole to a connected account."""
    account = _get_org_account(db, current_user.org_id, account_id)
    rem_aws_acct_id = extract_account_id_from_arn(payload.remediation_role_arn)
    if account.aws_account_id and rem_aws_acct_id != account.aws_account_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Remediation role belongs to AWS account {rem_aws_acct_id}, "
                f"expected {account.aws_account_id}"
            ),
        )

    ctx = _kms_context(account.org_id, account.id)
    external_id = kms.decrypt(account.external_id_encrypted, context=ctx)
    rem_result = sts.verify_role(
        role_arn=payload.remediation_role_arn,
        external_id=external_id,
        session_name=f"cg-rem-verify-{str(account.id)[:8]}",
    )
    if not rem_result.success:
        record_audit_event(
            db,
            org_id=current_user.org_id,
            actor_user_id=current_user.id,
            action="account.remediation_role_attached",
            target_type="aws_account",
            target_id=str(account.id),
            status="failed",
            details={"error": rem_result.error_message},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=rem_result.error_message or "Unable to assume remediation role",
        )

    now = datetime.now(UTC)
    account.remediation_role_arn_encrypted = kms.encrypt(payload.remediation_role_arn, context=ctx)
    account.last_verified_at = now
    account.last_error = None
    if account.status == AccountStatus.PENDING:
        account.aws_account_id = rem_aws_acct_id

    record_audit_event(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        action="account.remediation_role_attached",
        target_type="aws_account",
        target_id=str(account.id),
        status="success",
        details={"aws_account_id": account.aws_account_id},
    )
    db.commit()
    db.refresh(account)
    invalidate_org_cache(current_user.org_id)

    return VerifyAccountResponse(
        account_id=account.id,
        status=account.status,
        aws_account_id=account.aws_account_id,
        assumed_arn=rem_result.assumed_arn,
        remediation_verified=True,
        error_message=None,
        verified_at=account.last_verified_at,
    )


@router.get("", response_model=list[AccountResponse])
def list_accounts(
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
    kms: KmsEncryptionService = Depends(get_kms_service),
) -> list[AccountResponse]:
    cache_key = f"org:{current_user.org_id}:accounts"
    cached = api_cache.get(cache_key)
    if cached is not None:
        return cached

    accounts = list(
        db.scalars(
            select(AWSAccount)
            .where(AWSAccount.org_id == current_user.org_id)
            .order_by(AWSAccount.created_at.desc())
        )
    )
    items = [_to_account_response(acct, kms) for acct in accounts]
    api_cache.set(cache_key, items, ttl_seconds=20.0)
    return items


@router.get("/{account_id}", response_model=AccountResponse)
def get_account(
    account_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
    kms: KmsEncryptionService = Depends(get_kms_service),
) -> AccountResponse:
    account = _get_org_account(db, current_user.org_id, account_id)
    return _to_account_response(account, kms)


@router.post("/sample-data", response_model=AccountResponse, status_code=status.HTTP_201_CREATED)
def load_sample_data(
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    kms: KmsEncryptionService = Depends(get_kms_service),
) -> AccountResponse:
    """Seed an isolated read-only sample AWS account for exploring before connecting."""
    existing = db.scalar(
        select(AWSAccount).where(
            AWSAccount.org_id == current_user.org_id,
            AWSAccount.aws_account_id == "000000000999",
            AWSAccount.name == "Sample Sandbox AWS (Demo)",
        )
    )
    if existing:
        return _to_account_response(existing, kms)

    now = datetime.now(UTC)
    acct_id = uuid.uuid4()
    ctx = _kms_context(current_user.org_id, acct_id)
    ext_id = generate_external_id()
    account = AWSAccount(
        id=acct_id,
        org_id=current_user.org_id,
        name="Sample Sandbox AWS (Demo)",
        aws_account_id="000000000999",
        role_arn_encrypted=kms.encrypt(
            "arn:aws:iam::000000000999:role/CostGuardScanRole-Demo", context=ctx
        ),
        remediation_role_arn_encrypted=None,
        external_id_encrypted=kms.encrypt(ext_id, context=ctx),
        status=AccountStatus.CONNECTED,
        last_verified_at=now,
    )
    db.add(account)
    db.flush()

    scan_id = uuid.uuid4()
    scan = ScanJob(
        id=scan_id,
        org_id=current_user.org_id,
        aws_account_id=acct_id,
        triggered_by_user_id=current_user.id,
        trigger=ScanTrigger.MANUAL,
        status=ScanStatus.COMPLETED,
        regions_scanned=["us-east-1", "us-west-2"],
        findings_count=5,
        total_monthly_savings_usd=Decimal("184.45"),
        region_errors={},
        started_at=now - timedelta(seconds=24),
        completed_at=now,
    )
    db.add(scan)
    db.flush()

    sample_findings = [
        (
            "vol-0a3f9c2b7d1e4a8f5",
            "ap-south-1",
            "ebs_volume",
            "Unattached 250 GB gp3 volume idle for 21 days (demo data)",
            Decimal("20.00"),
            RiskLevel.LOW,
            "delete_volume",
            {"Owner": "priya.nair", "environment": "staging"},
            "priya.nair",
            OwnerType.IAM_USER,
            AttributionMethod.TAG,
            AttributionConfidence.HIGH,
            Decimal("20.00"),
        ),
        (
            "eipalloc-0c91f482b1d7e302a",
            "eu-west-1",
            "elastic_ip",
            "Unassociated Elastic IP incurring idle IPv4 charges for 29 days (demo data)",
            Decimal("3.65"),
            RiskLevel.LOW,
            "release_eip",
            {},
            "devon.patel",
            OwnerType.IAM_USER,
            AttributionMethod.CLOUDTRAIL,
            AttributionConfidence.MEDIUM,
            Decimal("3.65"),
        ),
        (
            "i-07be41c9d2a3f6e10",
            "us-east-1",
            "ec2_instance",
            "Idle m5.large instance averaging 1.8% CPU over 14d (demo data)",
            Decimal("70.08"),
            RiskLevel.MEDIUM,
            "stop_instance",
            {"Owner": "devon.patel"},
            "devon.patel",
            OwnerType.IAM_USER,
            AttributionMethod.TAG,
            AttributionConfidence.HIGH,
            Decimal("70.08"),
        ),
        (
            "nat-03b8d47e9f1a6c204",
            "ap-southeast-1",
            "nat_gateway",
            "NAT Gateway processed 142 KB over 14d (demo data)",
            Decimal("32.85"),
            RiskLevel.MEDIUM,
            "delete_load_balancer",
            {},
            "Unattributed",
            OwnerType.UNKNOWN,
            AttributionMethod.NONE,
            AttributionConfidence.NONE,
            Decimal("32.85"),
        ),
        (
            "cg-billing-exports-ap-south-1",
            "ap-south-1",
            "s3_bucket",
            "Bucket lacks S3 lifecycle transition policy (demo data)",
            Decimal("57.87"),
            RiskLevel.LOW,
            "add_s3_lifecycle",
            {"Owner": "priya.nair"},
            "priya.nair",
            OwnerType.IAM_USER,
            AttributionMethod.TAG,
            AttributionConfidence.HIGH,
            Decimal("57.87"),
        ),
    ]

    for (
        res_id,
        region,
        res_type,
        reason,
        savings,
        risk,
        action,
        tags,
        owner,
        owner_type,
        method,
        confidence,
        est_cost,
    ) in sample_findings:
        db.add(
            Finding(
                org_id=current_user.org_id,
                aws_account_id=acct_id,
                last_scan_id=scan_id,
                resource_id=res_id,
                region=region,
                resource_type=res_type,
                reason=reason,
                evidence={"sample_data": True},
                tags=tags,
                estimated_monthly_savings_usd=savings,
                risk_level=risk,
                recommended_action=action,
                status=FindingStatus.OPEN,
                consecutive_scans=2,
                first_seen_at=now - timedelta(days=9),
                last_seen_at=now,
            )
        )
        db.add(
            ResourceAttribution(
                org_id=current_user.org_id,
                account_id=acct_id,
                resource_id=res_id,
                resource_type=res_type,
                region=region,
                owner=owner,
                owner_type=owner_type,
                method=method,
                confidence=confidence,
                evidence_json={"source": "sample_sandbox", "tag_key": "Owner"}
                if method == AttributionMethod.TAG
                else {"source": "sample_sandbox", "reason": "sample fallback"},
                estimated_monthly_cost_usd=est_cost,
                waste_monthly_cost_usd=savings,
                first_seen=now - timedelta(days=9),
                last_verified=now,
            )
        )

    today = now.date()
    for owner_name, est, waste in [
        ("priya.nair", Decimal("77.87"), Decimal("77.87")),
        ("devon.patel", Decimal("73.73"), Decimal("73.73")),
        ("Unattributed", Decimal("32.85"), Decimal("32.85")),
    ]:
        db.add(
            OwnerCostDaily(
                org_id=current_user.org_id,
                account_id=acct_id,
                owner=owner_name,
                date=today,
                estimated_cost=est,
                waste_cost=waste,
                billed_cost=None,
            )
        )

    record_audit_event(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        action="account.sample_data_loaded",
        target_type="aws_account",
        target_id=str(acct_id),
        details={"sample": True, "findings": 5},
    )
    db.commit()
    db.refresh(account)
    invalidate_org_cache(current_user.org_id)
    return _to_account_response(account, kms)


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    account_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> None:
    account = _get_org_account(db, current_user.org_id, account_id)
    record_audit_event(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        action="account.disconnect",
        target_type="aws_account",
        target_id=str(account.id),
        details={
            "aws_account_id": account.aws_account_id,
            "name": account.name,
            "credit_consumed": account.credit_consumed,
        },
    )
    # Intentionally never refund Organization.account_credits_used on disconnect.
    db.delete(account)
    db.commit()
    invalidate_org_cache(current_user.org_id)
