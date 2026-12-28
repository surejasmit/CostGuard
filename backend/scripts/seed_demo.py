"""Seed a realistic multi-account AWS demo workspace for CostGuard UI & screenshots.

Usage:
    cd backend
    .\\.venv\\Scripts\\python.exe scripts/seed_demo.py
"""

from __future__ import annotations

import sys
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

# Allow running from backend/ or repo root
_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from sqlalchemy import delete, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.security import generate_external_id, hash_password  # noqa: E402
from app.services.kms import KmsEncryptionService  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models.attribution import (  # noqa: E402
    AttributionConfidence,
    AttributionMethod,
    AttributionSettings,
    OwnerCostDaily,
    OwnerMapping,
    OwnerType,
    ResourceAttribution,
)
from app.models.audit_log import AuditLog  # noqa: E402
from app.models.aws_account import AccountStatus, AWSAccount  # noqa: E402
from app.models.finding import Finding, FindingStatus, RiskLevel  # noqa: E402
from app.models.notification_channel import NotificationChannel, NotificationChannelType  # noqa: E402
from app.models.organization import Organization  # noqa: E402
from app.models.remediation_job import RemediationJob, RemediationStatus  # noqa: E402
from app.models.remediation_policy import PolicyMode, RemediationPolicy  # noqa: E402
from app.models.scan_job import ScanJob, ScanStatus, ScanTrigger  # noqa: E402
from app.models.scan_schedule import ScanSchedule, ScheduleCadence  # noqa: E402
from app.models.user import User, UserRole  # noqa: E402
from app.services.cache import invalidate_org_cache  # noqa: E402

DEMO_EMAIL = "demo@costguard.dev"
DEMO_PASSWORD = "DemoUser#2026!"  # noqa: S105
DEMO_ORG_NAME = "CostGuard Demo Workspace"


def seed_demo_org(db: Session) -> dict[str, str]:
    kms = KmsEncryptionService()
    now = datetime.now(UTC)

    user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
    if user:
        org = db.get(Organization, user.org_id)
        if org:
            org.plan = "team"
            org.subscription_status = "active"
            org.account_credits_used = 0
            # Clean existing demo org data so re-running is idempotent
            db.execute(delete(AuditLog).where(AuditLog.org_id == org.id))
            db.execute(delete(NotificationChannel).where(NotificationChannel.org_id == org.id))
            db.execute(delete(ScanSchedule).where(ScanSchedule.org_id == org.id))
            db.execute(delete(RemediationPolicy).where(RemediationPolicy.org_id == org.id))
            db.execute(delete(RemediationJob).where(RemediationJob.org_id == org.id))
            db.execute(delete(OwnerCostDaily).where(OwnerCostDaily.org_id == org.id))
            db.execute(delete(OwnerMapping).where(OwnerMapping.org_id == org.id))
            db.execute(delete(ResourceAttribution).where(ResourceAttribution.org_id == org.id))
            db.execute(delete(AttributionSettings).where(AttributionSettings.org_id == org.id))
            db.execute(delete(Finding).where(Finding.org_id == org.id))
            db.execute(delete(ScanJob).where(ScanJob.org_id == org.id))
            db.execute(delete(AWSAccount).where(AWSAccount.org_id == org.id))
            db.flush()
    else:
        org = Organization(name=DEMO_ORG_NAME, plan="team", subscription_status="active")
        db.add(org)
        db.flush()
        user = User(
            org_id=org.id,
            email=DEMO_EMAIL,
            full_name="Priya Nair",
            hashed_password=hash_password(DEMO_PASSWORD),
            role=UserRole.OWNER,
            is_active=True,
            email_verified=True,
        )
        db.add(user)
        db.flush()

    assert org is not None

    # Two realistic demo AWS accounts (one with RemediationRole, one read-only)
    acct_prod_id = uuid.uuid4()
    ctx_prod = {"org_id": str(org.id), "account_id": str(acct_prod_id)}
    acct_prod = AWSAccount(
        id=acct_prod_id,
        org_id=org.id,
        name="payments-staging (Demo data)",
        aws_account_id="482910475102",
        role_arn_encrypted=kms.encrypt(
            "arn:aws:iam::482910475102:role/CostGuardScanRole", context=ctx_prod
        ),
        remediation_role_arn_encrypted=kms.encrypt(
            "arn:aws:iam::482910475102:role/CostGuardRemediationRole", context=ctx_prod
        ),
        external_id_encrypted=kms.encrypt(generate_external_id(), context=ctx_prod),
        status=AccountStatus.CONNECTED,
        last_verified_at=now - timedelta(minutes=18),
    )

    acct_analytics_id = uuid.uuid4()
    ctx_ana = {"org_id": str(org.id), "account_id": str(acct_analytics_id)}
    acct_analytics = AWSAccount(
        id=acct_analytics_id,
        org_id=org.id,
        name="data-sandbox-ap (Demo data)",
        aws_account_id="739104826519",
        role_arn_encrypted=kms.encrypt(
            "arn:aws:iam::739104826519:role/CostGuardScanRole", context=ctx_ana
        ),
        remediation_role_arn_encrypted=None,
        external_id_encrypted=kms.encrypt(generate_external_id(), context=ctx_ana),
        status=AccountStatus.CONNECTED,
        last_verified_at=now - timedelta(hours=3, minutes=12),
    )

    db.add_all([acct_prod, acct_analytics])
    db.flush()

    # 10-point realistic scan history over last 14 days (irregular counts & waste)
    scan_history_specs = [
        (13, Decimal("1142.80"), 19, ScanStatus.COMPLETED, ScanTrigger.SCHEDULED, acct_prod_id),
        (11, Decimal("1089.35"), 17, ScanStatus.COMPLETED, ScanTrigger.SCHEDULED, acct_prod_id),
        (9, Decimal("1031.60"), 16, ScanStatus.PARTIAL, ScanTrigger.SCHEDULED, acct_prod_id),
        (7, Decimal("964.22"), 15, ScanStatus.COMPLETED, ScanTrigger.MANUAL, acct_prod_id),
        (5, Decimal("891.40"), 14, ScanStatus.COMPLETED, ScanTrigger.SCHEDULED, acct_prod_id),
        (3, Decimal("849.75"), 13, ScanStatus.COMPLETED, ScanTrigger.SCHEDULED, acct_prod_id),
        (1, Decimal("812.64"), 12, ScanStatus.COMPLETED, ScanTrigger.SCHEDULED, acct_prod_id),
        (0, Decimal("778.64"), 11, ScanStatus.COMPLETED, ScanTrigger.MANUAL, acct_prod_id),
    ]

    latest_prod_scan_id: uuid.UUID | None = None
    for days_ago, waste_amt, f_count, st, trig, aid in scan_history_specs:
        sid = uuid.uuid4()
        started = now - timedelta(days=days_ago, minutes=12)
        completed = started + timedelta(seconds=47)
        region_errs = (
            {"me-central-1": "Opt-in region not enabled for account 482910475102"}
            if st == ScanStatus.PARTIAL
            else {}
        )
        db.add(
            ScanJob(
                id=sid,
                org_id=org.id,
                aws_account_id=aid,
                triggered_by_user_id=user.id if trig == ScanTrigger.MANUAL else None,
                trigger=trig,
                status=st,
                regions_scanned=["ap-south-1", "us-east-1", "eu-west-1", "ap-southeast-1", "us-west-2"],
                findings_count=f_count,
                total_monthly_savings_usd=waste_amt,
                region_errors=region_errs,
                started_at=started,
                completed_at=completed,
                created_at=started,
            )
        )
        latest_prod_scan_id = sid

    ana_scan_id = uuid.uuid4()
    ana_started = now - timedelta(hours=3, minutes=9)
    db.add(
        ScanJob(
            id=ana_scan_id,
            org_id=org.id,
            aws_account_id=acct_analytics_id,
            triggered_by_user_id=user.id,
            trigger=ScanTrigger.MANUAL,
            status=ScanStatus.COMPLETED,
            regions_scanned=["ap-south-1", "ap-southeast-1"],
            findings_count=4,
            total_monthly_savings_usd=Decimal("412.17"),
            region_errors={},
            started_at=ana_started,
            completed_at=ana_started + timedelta(seconds=31),
            created_at=ana_started,
        )
    )
    db.flush()

    assert latest_prod_scan_id is not None

    # Realistic textured findings across 5 regions with varied ages, tags, and edge cases
    finding_specs = [
        # --- payments-staging (open) ---
        {
            "account_id": acct_prod_id,
            "scan_id": latest_prod_scan_id,
            "res_id": "i-07be41c9d2a3f6e10",
            "arn": "arn:aws:ec2:us-east-1:482910475102:instance/i-07be41c9d2a3f6e10",
            "region": "us-east-1",
            "type": "ec2_instance",
            "reason": "c6i.xlarge averaged 2.3% CPU and 18 KB/min network over 14d (demo data)",
            "evidence": {"instance_type": "c6i.xlarge", "avg_cpu_14d": 2.3, "age_days": 37, "demo": True},
            "tags": {"Owner": "devon.patel", "Team": "checkout-worker", "env": "staging"},
            "savings": Decimal("124.10"),
            "risk": RiskLevel.MEDIUM,
            "action": "stop_instance",
            "status": FindingStatus.OPEN,
            "scans": 6,
            "days": 14,
            "owner": "devon.patel",
            "owner_type": OwnerType.IAM_USER,
            "method": AttributionMethod.TAG,
            "confidence": AttributionConfidence.HIGH,
            "est_cost": Decimal("124.10"),
        },
        {
            "account_id": acct_prod_id,
            "scan_id": latest_prod_scan_id,
            "res_id": "vol-0a3f9c2b7d1e4a8f5",
            "arn": "arn:aws:ec2:ap-south-1:482910475102:volume/vol-0a3f9c2b7d1e4a8f5",
            "region": "ap-south-1",
            "type": "ebs_volume",
            "reason": "Unattached 320 GB gp3 volume detached for 41 days after EKS node drain (demo data)",
            "evidence": {"size_gb": 320, "volume_type": "gp3", "days_unattached": 41, "demo": True},
            "tags": {"Owner": "priya.nair", "Team": "payments-core", "env": "staging"},
            "savings": Decimal("25.60"),
            "risk": RiskLevel.LOW,
            "action": "delete_volume",
            "status": FindingStatus.OPEN,
            "scans": 8,
            "days": 41,
            "owner": "priya.nair",
            "owner_type": OwnerType.IAM_USER,
            "method": AttributionMethod.TAG,
            "confidence": AttributionConfidence.HIGH,
            "est_cost": Decimal("25.60"),
        },
        {
            "account_id": acct_prod_id,
            "scan_id": latest_prod_scan_id,
            "res_id": "snap-0f82c19d4e7a2b513",
            "arn": "arn:aws:ec2:ap-south-1:482910475102:snapshot/snap-0f82c19d4e7a2b513",
            "region": "ap-south-1",
            "type": "ebs_snapshot",
            "reason": "1.4 TB orphaned snapshot from terminated volume vol-0419e7a2b, 128 days old (demo data)",
            "evidence": {"volume_size_gb": 1400, "age_days": 128, "source_volume_exists": False, "demo": True},
            "tags": {"Owner": "priya.nair", "Team": "payments-core"},
            "savings": Decimal("71.68"),
            "risk": RiskLevel.LOW,
            "action": "delete_snapshot",
            "status": FindingStatus.OPEN,
            "scans": 11,
            "days": 128,
            "owner": "priya.nair",
            "owner_type": OwnerType.IAM_USER,
            "method": AttributionMethod.TAG,
            "confidence": AttributionConfidence.HIGH,
            "est_cost": Decimal("71.68"),
        },
        {
            "account_id": acct_prod_id,
            "scan_id": latest_prod_scan_id,
            "res_id": "nat-03b8d47e9f1a6c204",
            "arn": "arn:aws:ec2:ap-southeast-1:482910475102:natgateway/nat-03b8d47e9f1a6c204",
            "region": "ap-southeast-1",
            "type": "nat_gateway",
            "reason": "NAT Gateway processed 142 KB total over 14 days in idle VPC subnet (demo data)",
            "evidence": {"bytes_out_14d": 145408, "active_connections_max": 1, "demo": True},
            "tags": {},
            "savings": Decimal("34.10"),
            "risk": RiskLevel.MEDIUM,
            "action": "delete_load_balancer",
            "status": FindingStatus.OPEN,
            "scans": 5,
            "days": 19,
            "owner": "Unattributed",
            "owner_type": OwnerType.UNKNOWN,
            "method": AttributionMethod.NONE,
            "confidence": AttributionConfidence.NONE,
            "est_cost": Decimal("34.10"),
        },
        {
            "account_id": acct_prod_id,
            "scan_id": latest_prod_scan_id,
            "res_id": "i-094f2a8c1e6d5b301",
            "arn": "arn:aws:ec2:us-west-2:482910475102:instance/i-094f2a8c1e6d5b301",
            "region": "us-west-2",
            "type": "ec2_instance",
            "reason": "m5.large staging node idle for 18 days (pending approval in queue) (demo data)",
            "evidence": {"instance_type": "m5.large", "avg_cpu_14d": 1.4, "demo": True},
            "tags": {"Owner": "devon.patel", "env": "qa"},
            "savings": Decimal("83.40"),
            "risk": RiskLevel.MEDIUM,
            "action": "stop_instance",
            "status": FindingStatus.OPEN,
            "scans": 7,
            "days": 18,
            "owner": "devon.patel",
            "owner_type": OwnerType.IAM_USER,
            "method": AttributionMethod.TAG,
            "confidence": AttributionConfidence.HIGH,
            "est_cost": Decimal("83.40"),
            "job": "pending",
        },
        {
            "account_id": acct_prod_id,
            "scan_id": latest_prod_scan_id,
            "res_id": "vol-0d71b3e8a9c4f2109",
            "arn": "arn:aws:ec2:us-east-1:482910475102:volume/vol-0d71b3e8a9c4f2109",
            "region": "us-east-1",
            "type": "ebs_volume",
            "reason": "Unattached 500 GB gp2 volume idle 34 days (remediation failed IAM permission check) (demo data)",
            "evidence": {"size_gb": 500, "volume_type": "gp2", "days_unattached": 34, "demo": True},
            "tags": {"Owner": "marco.rossi", "Team": "api-gateway"},
            "savings": Decimal("50.00"),
            "risk": RiskLevel.LOW,
            "action": "delete_volume",
            "status": FindingStatus.OPEN,
            "scans": 9,
            "days": 34,
            "owner": "marco.rossi",
            "owner_type": OwnerType.IAM_USER,
            "method": AttributionMethod.TAG,
            "confidence": AttributionConfidence.HIGH,
            "est_cost": Decimal("50.00"),
            "job": "failed",
        },
        {
            "account_id": acct_prod_id,
            "scan_id": latest_prod_scan_id,
            "res_id": "vol-082a4e1c7f9b3d620",
            "arn": "arn:aws:ec2:ap-south-1:482910475102:volume/vol-082a4e1c7f9b3d620",
            "region": "ap-south-1",
            "type": "ebs_volume",
            "reason": "160 GB gp3 volume restored from backup snapshot last week; review retention (demo data)",
            "evidence": {"size_gb": 160, "volume_type": "gp3", "restored_from": "snap-0b99e1c4a2d7f8031", "demo": True},
            "tags": {"Owner": "priya.nair", "Team": "payments-core"},
            "savings": Decimal("12.80"),
            "risk": RiskLevel.LOW,
            "action": "delete_volume",
            "status": FindingStatus.OPEN,
            "scans": 3,
            "days": 9,
            "owner": "priya.nair",
            "owner_type": OwnerType.IAM_USER,
            "method": AttributionMethod.TAG,
            "confidence": AttributionConfidence.HIGH,
            "est_cost": Decimal("12.80"),
            "job": "rolled_back",
        },
        {
            "account_id": acct_prod_id,
            "scan_id": latest_prod_scan_id,
            "res_id": "alb/staging-graphql-edge/8a19c2f4d0e5b612",
            "arn": "arn:aws:elasticloadbalancing:us-east-1:482910475102:loadbalancer/app/staging-graphql-edge/8a19c2f4d0e5b612",
            "region": "us-east-1",
            "type": "load_balancer",
            "reason": "Application Load Balancer has 0 registered healthy targets for 19 days (demo data)",
            "evidence": {"healthy_targets": 0, "request_count_14d": 12, "demo": True},
            "tags": {"Owner": "marco.rossi", "Team": "api-gateway"},
            "savings": Decimal("18.40"),
            "risk": RiskLevel.MEDIUM,
            "action": "delete_load_balancer",
            "status": FindingStatus.OPEN,
            "scans": 5,
            "days": 19,
            "owner": "marco.rossi",
            "owner_type": OwnerType.IAM_USER,
            "method": AttributionMethod.TAG,
            "confidence": AttributionConfidence.HIGH,
            "est_cost": Decimal("18.40"),
        },
        {
            "account_id": acct_prod_id,
            "scan_id": latest_prod_scan_id,
            "res_id": "eipalloc-0c91f482b1d7e302a",
            "arn": "arn:aws:ec2:eu-west-1:482910475102:elastic-ip/eipalloc-0c91f482b1d7e302a",
            "region": "eu-west-1",
            "type": "elastic_ip",
            "reason": "Unassociated public IPv4 address billing $0.005/hr for 29 days (demo data)",
            "evidence": {"public_ip": "54.73.112.48", "days_unassociated": 29, "demo": True},
            "tags": {},
            "savings": Decimal("3.65"),
            "risk": RiskLevel.LOW,
            "action": "release_eip",
            "status": FindingStatus.OPEN,
            "scans": 7,
            "days": 29,
            "owner": "terraform-ci",
            "owner_type": OwnerType.ASSUMED_ROLE,
            "method": AttributionMethod.CLOUDTRAIL,
            "confidence": AttributionConfidence.MEDIUM,
            "est_cost": Decimal("3.65"),
        },
        {
            "account_id": acct_prod_id,
            "scan_id": latest_prod_scan_id,
            "res_id": "cg-billing-exports-ap-south-1",
            "arn": "arn:aws:s3:::cg-billing-exports-ap-south-1",
            "region": "ap-south-1",
            "type": "s3_bucket",
            "reason": "Missing S3 Intelligent-Tiering lifecycle rule and 14 stale multipart uploads (84 GB) (demo data)",
            "evidence": {"incomplete_multipart_gb": 84.2, "object_count_approx": 142890, "demo": True},
            "tags": {"Owner": "priya.nair", "Team": "payments-core"},
            "savings": Decimal("19.63"),
            "risk": RiskLevel.LOW,
            "action": "add_s3_lifecycle",
            "status": FindingStatus.OPEN,
            "scans": 4,
            "days": 21,
            "owner": "priya.nair",
            "owner_type": OwnerType.IAM_USER,
            "method": AttributionMethod.TAG,
            "confidence": AttributionConfidence.HIGH,
            "est_cost": Decimal("68.40"),
        },
        {
            "account_id": acct_prod_id,
            "scan_id": latest_prod_scan_id,
            "res_id": "ami-0a44c2e1f9b8d7013",
            "arn": "arn:aws:ec2:us-east-1::image/ami-0a44c2e1f9b8d7013",
            "region": "us-east-1",
            "type": "ami",
            "reason": "Unused 190-day-old Packer AMI referencing 120 GB backing snapshot (demo data)",
            "evidence": {"age_days": 190, "backing_gb": 120, "demo": True},
            "tags": {},
            "savings": Decimal("6.48"),
            "risk": RiskLevel.LOW,
            "action": "deregister_ami",
            "status": FindingStatus.OPEN,
            "scans": 10,
            "days": 67,
            "owner": "terraform-ci",
            "owner_type": OwnerType.ASSUMED_ROLE,
            "method": AttributionMethod.CLOUDTRAIL,
            "confidence": AttributionConfidence.MEDIUM,
            "est_cost": Decimal("6.48"),
        },
        # Ignored resource (costguard:ignore=true edge case)
        {
            "account_id": acct_prod_id,
            "scan_id": latest_prod_scan_id,
            "res_id": "db-analytics-replica-02",
            "arn": "arn:aws:rds:ap-south-1:482910475102:db:db-analytics-replica-02",
            "region": "ap-south-1",
            "type": "rds_instance",
            "reason": "db.t3.small stopped 22 days ago still billing 200 GB gp2 storage; excluded via costguard:ignore=true (demo data)",
            "evidence": {"db_instance_class": "db.t3.small", "allocated_storage_gb": 200, "demo": True},
            "tags": {"Owner": "priya.nair", "costguard:ignore": "true"},
            "savings": Decimal("23.00"),
            "risk": RiskLevel.HIGH,
            "action": "delete_rds_instance",
            "status": FindingStatus.IGNORED,
            "scans": 6,
            "days": 22,
            "owner": "priya.nair",
            "owner_type": OwnerType.IAM_USER,
            "method": AttributionMethod.TAG,
            "confidence": AttributionConfidence.HIGH,
            "est_cost": Decimal("23.00"),
        },
        # Already remediated resource contributing to Realized Savings
        {
            "account_id": acct_prod_id,
            "scan_id": latest_prod_scan_id,
            "res_id": "vol-0c14a9b2e8d3f5711",
            "arn": "arn:aws:ec2:eu-west-1:482910475102:volume/vol-0c14a9b2e8d3f5711",
            "region": "eu-west-1",
            "type": "ebs_volume",
            "reason": "400 GB gp2 volume deleted cleanly after pre-delete snapshot snap-0e44a7c2b1d9f3082 (demo data)",
            "evidence": {"size_gb": 400, "volume_type": "gp2", "demo": True},
            "tags": {"Owner": "devon.patel", "Team": "checkout-worker"},
            "savings": Decimal("40.00"),
            "risk": RiskLevel.LOW,
            "action": "delete_volume",
            "status": FindingStatus.REMEDIATED,
            "scans": 4,
            "days": 31,
            "owner": "devon.patel",
            "owner_type": OwnerType.IAM_USER,
            "method": AttributionMethod.TAG,
            "confidence": AttributionConfidence.HIGH,
            "est_cost": Decimal("40.00"),
            "job": "succeeded",
        },
        # --- data-sandbox-ap (read-only account) ---
        {
            "account_id": acct_analytics_id,
            "scan_id": ana_scan_id,
            "res_id": "i-055d8f1e2c3a4b908",
            "arn": "arn:aws:ec2:ap-southeast-1:739104826519:instance/i-055d8f1e2c3a4b908",
            "region": "ap-southeast-1",
            "type": "ec2_instance",
            "reason": "r6g.large notebook instance idle at 1.1% CPU over 14d (demo data)",
            "evidence": {"instance_type": "r6g.large", "avg_cpu_14d": 1.1, "demo": True},
            "tags": {},
            "savings": Decimal("91.98"),
            "risk": RiskLevel.MEDIUM,
            "action": "stop_instance",
            "status": FindingStatus.OPEN,
            "scans": 3,
            "days": 16,
            "owner": "Unattributed",
            "owner_type": OwnerType.UNKNOWN,
            "method": AttributionMethod.NONE,
            "confidence": AttributionConfidence.NONE,
            "est_cost": Decimal("91.98"),
        },
        {
            "account_id": acct_analytics_id,
            "scan_id": ana_scan_id,
            "res_id": "db-warehouse-bench-01",
            "arn": "arn:aws:rds:ap-south-1:739104826519:db:db-warehouse-bench-01",
            "region": "ap-south-1",
            "type": "rds_instance",
            "reason": "db.m5.large benchmark DB averaged 0.4 connections over 14d (demo data)",
            "evidence": {"db_instance_class": "db.m5.large", "connections_14d": 0.4, "demo": True},
            "tags": {"Owner": "ananya.rao", "Team": "data-platform"},
            "savings": Decimal("247.34"),
            "risk": RiskLevel.HIGH,
            "action": "delete_rds_instance",
            "status": FindingStatus.OPEN,
            "scans": 4,
            "days": 24,
            "owner": "ananya.rao",
            "owner_type": OwnerType.IAM_USER,
            "method": AttributionMethod.TAG,
            "confidence": AttributionConfidence.HIGH,
            "est_cost": Decimal("312.80"),
        },
        {
            "account_id": acct_analytics_id,
            "scan_id": ana_scan_id,
            "res_id": "vol-09e1f2c3a4b5d6780",
            "arn": "arn:aws:ec2:ap-south-1:739104826519:volume/vol-09e1f2c3a4b5d6780",
            "region": "ap-south-1",
            "type": "ebs_volume",
            "reason": "Unattached 728 GB io1/gp3 scratch volume idle for 19 days (demo data)",
            "evidence": {"size_gb": 728, "volume_type": "gp3", "days_unattached": 19, "demo": True},
            "tags": {"Owner": "ananya.rao", "Team": "data-platform"},
            "savings": Decimal("72.85"),
            "risk": RiskLevel.LOW,
            "action": "delete_volume",
            "status": FindingStatus.OPEN,
            "scans": 3,
            "days": 19,
            "owner": "ananya.rao",
            "owner_type": OwnerType.IAM_USER,
            "method": AttributionMethod.TAG,
            "confidence": AttributionConfidence.HIGH,
            "est_cost": Decimal("72.85"),
        },
    ]

    finding_id_by_res: dict[str, uuid.UUID] = {}
    for spec in finding_specs:
        fid = uuid.uuid4()
        finding_id_by_res[spec["res_id"]] = fid
        first_seen = now - timedelta(days=spec["days"])
        db.add(
            Finding(
                id=fid,
                org_id=org.id,
                aws_account_id=spec["account_id"],
                last_scan_id=spec["scan_id"],
                resource_id=spec["res_id"],
                resource_arn=spec["arn"],
                region=spec["region"],
                resource_type=spec["type"],
                reason=spec["reason"],
                evidence=spec["evidence"],
                tags=spec["tags"],
                estimated_monthly_savings_usd=spec["savings"],
                risk_level=spec["risk"],
                recommended_action=spec["action"],
                status=spec["status"],
                consecutive_scans=spec["scans"],
                first_seen_at=first_seen,
                last_seen_at=now - timedelta(minutes=15),
            )
        )
        db.add(
            ResourceAttribution(
                org_id=org.id,
                account_id=spec["account_id"],
                resource_id=spec["res_id"],
                resource_arn=spec["arn"],
                resource_type=spec["type"],
                region=spec["region"],
                owner=spec["owner"],
                owner_type=spec["owner_type"],
                method=spec["method"],
                confidence=spec["confidence"],
                evidence_json=(
                    {"tag_key": "Owner", "tag_value": spec["owner"]}
                    if spec["method"] == AttributionMethod.TAG
                    else (
                        {"event_name": "AllocateAddress", "raw_identity": "terraform-ci"}
                        if spec["method"] == AttributionMethod.CLOUDTRAIL
                        else {"reason": "no Owner tag and no CloudTrail event within 90d"}
                    )
                ),
                estimated_monthly_cost_usd=spec["est_cost"],
                waste_monthly_cost_usd=spec["savings"] if spec["status"] == FindingStatus.OPEN else Decimal("0.00"),
                first_seen=first_seen,
                last_verified=now - timedelta(minutes=15),
            )
        )

        job_kind = spec.get("job")
        if job_kind == "pending":
            db.add(
                RemediationJob(
                    org_id=org.id,
                    aws_account_id=spec["account_id"],
                    finding_id=fid,
                    action_type=spec["action"],
                    idempotency_key=f"demo-pending-{fid}",
                    status=RemediationStatus.PENDING_APPROVAL,
                    requested_by_user_id=user.id,
                    decision_reason="Awaiting admin approval (medium risk m5.large stop, saves $83.40/mo)",
                    created_at=now - timedelta(hours=2, minutes=14),
                )
            )
        elif job_kind == "failed":
            db.add(
                RemediationJob(
                    org_id=org.id,
                    aws_account_id=spec["account_id"],
                    finding_id=fid,
                    action_type=spec["action"],
                    idempotency_key=f"demo-failed-{fid}",
                    status=RemediationStatus.FAILED,
                    requested_by_user_id=user.id,
                    approved_by_user_id=user.id,
                    approved_at=now - timedelta(days=1, hours=4),
                    error_message=(
                        "AccessDenied / UnauthorizedOperation: CostGuardRemediationRole lacks ec2:DeleteVolume "
                        "on arn:aws:ec2:us-east-1:482910475102:volume/vol-0d71b3e8a9c4f2109. "
                        "Update the CloudFormation stack with EnableRemediationRole=true and retry."
                    ),
                    created_at=now - timedelta(days=1, hours=5),
                )
            )
        elif job_kind == "rolled_back":
            db.add(
                RemediationJob(
                    org_id=org.id,
                    aws_account_id=spec["account_id"],
                    finding_id=fid,
                    action_type=spec["action"],
                    idempotency_key=f"demo-rollback-{fid}",
                    status=RemediationStatus.ROLLED_BACK,
                    requested_by_user_id=user.id,
                    approved_by_user_id=user.id,
                    approved_at=now - timedelta(days=6),
                    executed_at=now - timedelta(days=6),
                    rolled_back_at=now - timedelta(days=5, hours=18),
                    rolled_back_by_user_id=user.id,
                    backup_ref={"snapshot_id": "snap-0b99e1c4a2d7f8031", "restored_volume_id": "vol-082a4e1c7f9b3d620"},
                    decision_reason="Restored from pre-delete snapshot snap-0b99e1c4a2d7f8031 for QA verification",
                    created_at=now - timedelta(days=6),
                )
            )
        elif job_kind == "succeeded":
            db.add(
                RemediationJob(
                    org_id=org.id,
                    aws_account_id=spec["account_id"],
                    finding_id=fid,
                    action_type=spec["action"],
                    idempotency_key=f"demo-succeeded-{fid}",
                    status=RemediationStatus.SUCCEEDED,
                    requested_by_user_id=user.id,
                    approved_by_user_id=user.id,
                    approved_at=now - timedelta(days=3),
                    executed_at=now - timedelta(days=3),
                    backup_ref={"snapshot_id": "snap-0e44a7c2b1d9f3082"},
                    result_details={"monthly_savings_usd": 40.00, "region": "eu-west-1"},
                    decision_reason="Pre-delete snapshot snap-0e44a7c2b1d9f3082 verified before deletion",
                    created_at=now - timedelta(days=3),
                )
            )

    # Extra realized savings job so dashboard shows $147.82 realized across recent cleanups
    db.add(
        RemediationJob(
            org_id=org.id,
            aws_account_id=acct_prod_id,
            finding_id=finding_id_by_res["vol-0c14a9b2e8d3f5711"],
            action_type="delete_snapshot",
            idempotency_key=f"demo-succeeded-snap-{uuid.uuid4()}",
            status=RemediationStatus.SUCCEEDED,
            requested_by_user_id=user.id,
            approved_by_user_id=user.id,
            approved_at=now - timedelta(days=7),
            executed_at=now - timedelta(days=7),
            result_details={"monthly_savings_usd": 107.82, "region": "ap-south-1"},
            decision_reason="Auto-cleaned 14 aged snapshots past 90-day retention grace period",
            created_at=now - timedelta(days=7),
        )
    )

    # 7-day OwnerCostDaily series for OwnerCharts
    owner_daily_base = [
        ("priya.nair", Decimal("178.51"), Decimal("110.08"), Decimal("184.20")),
        ("devon.patel", Decimal("247.50"), Decimal("207.50"), Decimal("252.90")),
        ("marco.rossi", Decimal("68.40"), Decimal("68.40"), Decimal("71.15")),
        ("terraform-ci", Decimal("10.13"), Decimal("10.13"), Decimal("10.13")),
        ("Unattributed", Decimal("34.10"), Decimal("34.10"), None),
    ]
    for day_idx in range(7):
        d = (now - timedelta(days=6 - day_idx)).date()
        jitter = Decimal("1.00") + Decimal(day_idx - 3) * Decimal("0.015")
        for owner_name, est, waste, billed in owner_daily_base:
            db.add(
                OwnerCostDaily(
                    org_id=org.id,
                    account_id=acct_prod_id,
                    owner=owner_name,
                    date=d,
                    estimated_cost=(est * jitter).quantize(Decimal("0.01")),
                    waste_cost=waste,
                    billed_cost=(billed * jitter).quantize(Decimal("0.01")) if billed is not None else None,
                )
            )

    for owner_name, est, waste, billed in [
        ("ananya.rao", Decimal("385.65"), Decimal("320.19"), None),
        ("Unattributed", Decimal("91.98"), Decimal("91.98"), None),
    ]:
        db.add(
            OwnerCostDaily(
                org_id=org.id,
                account_id=acct_analytics_id,
                owner=owner_name,
                date=now.date(),
                estimated_cost=est,
                waste_cost=waste,
                billed_cost=billed,
            )
        )

    db.add_all(
        [
            AttributionSettings(
                org_id=org.id,
                account_id=acct_prod_id,
                tag_keys=["Owner", "Team", "CreatedBy", "aws:createdBy"],
                cloudtrail_enabled=True,
                athena_enabled=False,
                cost_explorer_enabled=True,
                retention_days=90,
            ),
            AttributionSettings(
                org_id=org.id,
                account_id=acct_analytics_id,
                tag_keys=["Owner", "Team", "CreatedBy"],
                cloudtrail_enabled=True,
                athena_enabled=False,
                cost_explorer_enabled=False,
                retention_days=90,
            ),
            OwnerMapping(
                org_id=org.id,
                account_id=acct_prod_id,
                raw_identity="arn:aws:sts::482910475102:assumed-role/GitHubDeployRole/gha-runner",
                display_name="terraform-ci",
                team="platform-infra",
            ),
        ]
    )

    # Policies
    for action_type, mode, grace, scans, max_act, max_usd in [
        ("delete_volume", PolicyMode.APPROVAL, 7, 2, 10, Decimal("350.00")),
        ("stop_instance", PolicyMode.APPROVAL, 7, 3, 5, Decimal("400.00")),
        ("release_eip", PolicyMode.AUTO, 7, 2, 15, Decimal("100.00")),
        ("delete_snapshot", PolicyMode.NOTIFY, 14, 3, 20, Decimal("500.00")),
        ("delete_load_balancer", PolicyMode.APPROVAL, 7, 3, 3, Decimal("250.00")),
        ("add_s3_lifecycle", PolicyMode.NOTIFY, 7, 2, 10, Decimal("300.00")),
        ("abort_multipart_uploads", PolicyMode.AUTO, 7, 2, 25, Decimal("200.00")),
    ]:
        db.add(
            RemediationPolicy(
                org_id=org.id,
                action_type=action_type,
                mode=mode,
                grace_period_days=grace,
                min_consecutive_scans=scans,
                allow_medium_high_auto=False,
                max_actions_per_run=max_act,
                max_savings_per_run_usd=max_usd,
                excluded_tags={"costguard:ignore": "true"},
                scoped_owners=[],
                notify_owner_before_auto=True,
            )
        )

    # Notification channel + Schedule
    db.add_all(
        [
            NotificationChannel(
                org_id=org.id,
                name="finops-staging-alerts",
                channel_type=NotificationChannelType.SLACK,
                target_encrypted=kms.encrypt(
                    "https://hooks.slack.com/services/T00000000/B00000000/demoWebhookMask",
                    context={"org_id": str(org.id)},
                ),
                target_preview="https://hooks.slack.com/.../demoWebhookMask",
                enabled=True,
            ),
            ScanSchedule(
                org_id=org.id,
                aws_account_id=acct_prod_id,
                cadence=ScheduleCadence.DAILY,
                hour_utc=2,
                cron_expression="0 2 * * *",
                eventbridge_schedule_name=f"costguard-demo-{str(acct_prod_id)[:8]}",
                enabled=True,
                last_run_at=now - timedelta(days=1),
                next_run_at=now + timedelta(hours=11),
            ),
        ]
    )

    # Realistic multi-day audit log
    audit_events = [
        (0, "scan.completed", "scan_job", str(latest_prod_scan_id), "success", {"findings": 11, "waste_usd": 421.74, "regions": 5}),
        (0, "remediation.requested", "finding", str(finding_id_by_res["i-094f2a8c1e6d5b301"]), "success", {"action": "stop_instance", "savings_usd": 83.40}),
        (1, "remediation.failed", "finding", str(finding_id_by_res["vol-0d71b3e8a9c4f2109"]), "failed", {"error": "UnauthorizedOperation", "missing_permission": "ec2:DeleteVolume"}),
        (2, "finding.ignored", "finding", str(finding_id_by_res["db-analytics-replica-02"]), "success", {"tag": "costguard:ignore=true", "resource_id": "db-analytics-replica-02"}),
        (3, "remediation.succeeded", "finding", str(finding_id_by_res["vol-0c14a9b2e8d3f5711"]), "success", {"snapshot_id": "snap-0e44a7c2b1d9f3082", "saved_usd": 40.00}),
        (5, "remediation.rolled_back", "finding", str(finding_id_by_res["vol-082a4e1c7f9b3d620"]), "success", {"restored_from": "snap-0b99e1c4a2d7f8031"}),
        (8, "policy.updated", "remediation_policy", "release_eip", "success", {"mode": "auto", "grace_period_days": 7}),
        (13, "account.connect", "aws_account", str(acct_prod_id), "success", {"aws_account_id": "482910475102", "role": "CostGuardScanRole"}),
    ]
    for idx, (days_ago, action, ttype, tid, st, details) in enumerate(audit_events):
        db.add(
            AuditLog(
                org_id=org.id,
                actor_user_id=user.id,
                action=action,
                target_type=ttype,
                target_id=tid,
                status=st,
                details=details,
                created_at=now - timedelta(days=days_ago, minutes=idx * 17 + 5),
            )
        )

    db.commit()
    invalidate_org_cache(org.id)
    return {
        "email": DEMO_EMAIL,
        "password": DEMO_PASSWORD,
        "org_id": str(org.id),
        "prod_account_id": str(acct_prod_id),
        "sandbox_account_id": str(acct_analytics_id),
    }


def main() -> None:
    with SessionLocal() as db:
        info = seed_demo_org(db)
    print("Seeded CostGuard demo workspace:")
    for k, v in info.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
