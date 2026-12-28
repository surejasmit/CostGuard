import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import boto3
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1.billing import get_razorpay_client
from app.core.config import get_settings
from app.main import app
from app.models.aws_account import AccountStatus, AWSAccount
from app.models.finding import Finding, RiskLevel
from app.models.organization import Organization, PlanTier
from app.models.remediation_job import RemediationJob, RemediationStatus
from app.models.scan_job import ScanJob, ScanStatus, ScanTrigger
from app.models.scan_schedule import ScheduleCadence, ScanSchedule
from app.services.entitlements import (
    Feature,
    count_connected_aws_accounts,
    has_feature,
    resolve_effective_tier,
)
from app.services.scheduler import SchedulerService
from app.workers.remediation_worker import RemediationWorker
from app.workers.scan_worker import ScanWorker

_TEST_KEY_ID = "rzp_test_unit_key_123"
_TEST_KEY_SECRET = "rzp_test_secret_456"
_TEST_WEBHOOK_SECRET = "whsec_test_secret_789"
_PLAN_GROWTH_INR_M = "plan_growth_inr_monthly_1"
_PLAN_TEAM_INR_M = "plan_team_inr_monthly_1"
_PLAN_GROWTH_USD_M = "plan_growth_usd_monthly_1"


def _configure_razorpay_settings(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", _TEST_KEY_ID)
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", _TEST_KEY_SECRET)
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", _TEST_WEBHOOK_SECRET)
    monkeypatch.setattr(settings, "RAZORPAY_TEST_MODE_ONLY", True)
    monkeypatch.setattr(settings, "RAZORPAY_PLAN_ID_GROWTH_MONTHLY_INR", _PLAN_GROWTH_INR_M)
    monkeypatch.setattr(settings, "RAZORPAY_PLAN_ID_TEAM_MONTHLY_INR", _PLAN_TEAM_INR_M)
    monkeypatch.setattr(settings, "RAZORPAY_PLAN_ID_GROWTH_MONTHLY_USD", _PLAN_GROWTH_USD_M)


def _register_owner(client: TestClient, email: str, org_name: str) -> tuple[dict[str, str], uuid.UUID]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Billing Owner",
            "organization_name": org_name,
        },
    )
    assert reg.status_code == 201, reg.text
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    return headers, uuid.UUID(me.json()["org_id"])


def _sign_webhook(payload: dict) -> tuple[bytes, str]:
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    sig = hmac.new(_TEST_WEBHOOK_SECRET.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    return raw, sig


def _sign_checkout(payment_id: str, subscription_id: str) -> str:
    msg = f"{payment_id}|{subscription_id}".encode("utf-8")
    return hmac.new(_TEST_KEY_SECRET.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _create_iam_role(iam, name: str, external_id: str) -> str:
    return iam.create_role(
        RoleName=name,
        AssumeRolePolicyDocument=json.dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": {"AWS": "arn:aws:iam::123456789012:root"},
                        "Action": "sts:AssumeRole",
                        "Condition": {"StringEquals": {"sts:ExternalId": external_id}},
                    }
                ],
            }
        ),
    )["Role"]["Arn"]


def _connect_aws_account(
    client: TestClient,
    aws_mocks: dict[str, object],
    headers: dict[str, str],
    name: str,
) -> dict:
    init = client.post(
        "/api/v1/accounts/onboarding",
        headers=headers,
        json={"name": name, "enable_remediation": True},
    )
    if init.status_code != 201:
        return {"status_code": init.status_code, "detail": init.json().get("detail")}
    account_id = init.json()["account_id"]
    ext_id = init.json()["external_id"]
    scan_arn = _create_iam_role(aws_mocks["iam"], f"Scan-{account_id[:8]}", ext_id)
    rem_arn = _create_iam_role(aws_mocks["iam"], f"Rem-{account_id[:8]}", ext_id)
    conn = client.post(
        f"/api/v1/accounts/{account_id}/connect",
        headers=headers,
        json={"role_arn": scan_arn, "remediation_role_arn": rem_arn},
    )
    return {"status_code": conn.status_code, "account_id": account_id, "body": conn.json()}


def test_unpaid_user_stays_on_starter_even_after_checkout_verify(
    client: TestClient,
    db_session: Session,
    monkeypatch,
) -> None:
    _configure_razorpay_settings(monkeypatch)
    fake_rzp = MagicMock()
    fake_rzp.create_subscription.return_value = {"id": "sub_unpaid_001"}
    app.dependency_overrides[get_razorpay_client] = lambda: fake_rzp

    headers, org_id = _register_owner(client, "unpaid@cg.io", "Starter Only Org")

    billing = client.get("/api/v1/billing", headers=headers)
    assert billing.status_code == 200
    assert billing.json()["effective_plan"] == "starter"
    assert billing.json()["subscription_status"] == "free"
    assert billing.json()["account_limit"] == 1

    # Creating a subscription must NOT unlock Growth
    sub_resp = client.post(
        "/api/v1/billing/subscriptions",
        headers=headers,
        json={"plan": "growth", "billing_cycle": "monthly", "currency": "INR"},
    )
    assert sub_resp.status_code == 201, sub_resp.text
    assert sub_resp.json()["subscription_id"] == "sub_unpaid_001"
    assert sub_resp.json()["key_id"] == _TEST_KEY_ID

    # Closing checkout or verifying signature only returns processing; org stays Starter
    verify_resp = client.post(
        "/api/v1/billing/verify",
        headers=headers,
        json={
            "razorpay_payment_id": "pay_001",
            "razorpay_subscription_id": "sub_unpaid_001",
            "razorpay_signature": _sign_checkout("pay_001", "sub_unpaid_001"),
        },
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["status"] == "processing"

    org = db_session.get(Organization, org_id)
    assert org is not None
    db_session.refresh(org)
    assert org.plan == "starter"
    assert org.subscription_status == "created"

    # Premium endpoints still blocked with HTTP 402
    assert (
        client.put(
            "/api/v1/policies/delete_volume",
            headers=headers,
            json={"mode": "auto"},
        ).status_code
        == 402
    )
    assert (
        client.post(
            "/api/v1/notifications",
            headers=headers,
            json={
                "name": "Blocked Slack",
                "channel_type": "slack",
                "target": "https://hooks.slack.com/services/T00/B00/XXX",
            },
        ).status_code
        == 402
    )


def test_webhook_signature_idempotency_out_of_order_and_upgrade_cancels_old_sub(
    client: TestClient,
    db_session: Session,
    monkeypatch,
) -> None:
    _configure_razorpay_settings(monkeypatch)
    fake_rzp = MagicMock()
    fake_rzp.create_subscription.side_effect = [
        {"id": "sub_growth_001"},
        {"id": "sub_team_002"},
    ]
    app.dependency_overrides[get_razorpay_client] = lambda: fake_rzp

    headers, org_id = _register_owner(client, "upgrade@cg.io", "Upgrade Org")

    # 1. Create Growth subscription
    sub1 = client.post(
        "/api/v1/billing/subscriptions",
        headers=headers,
        json={"plan": "growth", "billing_cycle": "monthly", "currency": "USD"},
    )
    assert sub1.status_code == 201
    assert sub1.json()["currency"] == "USD"
    assert sub1.json()["amount_minor"] == 4900

    # 2. Bad webhook signature is rejected (400), CSRF & auth not required
    bad_raw = json.dumps({"event": "subscription.charged"}).encode("utf-8")
    bad_resp = client.post(
        "/api/v1/billing/webhook",
        content=bad_raw,
        headers={"X-Razorpay-Signature": "bad_sig", "Content-Type": "application/json"},
    )
    assert bad_resp.status_code == 400

    # 3. Valid subscription.charged webhook unlocks Growth from server's plan_id mapping
    t1 = int((datetime.now(UTC) - timedelta(minutes=10)).timestamp())
    period_end_ts = int((datetime.now(UTC) + timedelta(days=30)).timestamp())
    charged_payload = {
        "event": "subscription.charged",
        "created_at": t1,
        "payload": {
            "subscription": {
                "entity": {
                    "id": "sub_growth_001",
                    "plan_id": _PLAN_GROWTH_USD_M,
                    "current_end": period_end_ts,
                    "notes": {"org_id": str(org_id)},
                }
            },
            "payment": {"entity": {"id": "pay_growth_1"}},
        },
    }
    raw1, sig1 = _sign_webhook(charged_payload)
    wh1 = client.post(
        "/api/v1/billing/webhook",
        content=raw1,
        headers={
            "X-Razorpay-Signature": sig1,
            "X-Razorpay-Event-Id": "evt_growth_1",
            "Content-Type": "application/json",
        },
    )
    assert wh1.status_code == 200
    assert wh1.json()["status"] == "processed"

    billing = client.get("/api/v1/billing", headers=headers).json()
    assert billing["effective_plan"] == "growth"
    assert billing["subscription_status"] == "active"

    # 4. Duplicate webhook has no extra effect
    wh_dup = client.post(
        "/api/v1/billing/webhook",
        content=raw1,
        headers={
            "X-Razorpay-Signature": sig1,
            "X-Razorpay-Event-Id": "evt_growth_1",
            "Content-Type": "application/json",
        },
    )
    assert wh_dup.status_code == 200
    assert wh_dup.json() == {"status": "ignored", "reason": "duplicate"}

    # 5. Out-of-order older webhook event is ignored
    older_payload = {
        "event": "subscription.halted",
        "created_at": t1 - 600,
        "payload": {
            "subscription": {"entity": {"id": "sub_growth_001", "notes": {"org_id": str(org_id)}}}
        },
    }
    raw_old, sig_old = _sign_webhook(older_payload)
    wh_old = client.post(
        "/api/v1/billing/webhook",
        content=raw_old,
        headers={
            "X-Razorpay-Signature": sig_old,
            "X-Razorpay-Event-Id": "evt_old_halted",
            "Content-Type": "application/json",
        },
    )
    assert wh_old.status_code == 200
    assert wh_old.json() == {"status": "ignored", "reason": "out_of_order"}
    assert client.get("/api/v1/billing", headers=headers).json()["effective_plan"] == "growth"

    # 6. Upgrade to Team creates pending subscription; webhook cancels prior active subscription
    sub2 = client.post(
        "/api/v1/billing/subscriptions",
        headers=headers,
        json={"plan": "team", "billing_cycle": "monthly", "currency": "INR"},
    )
    assert sub2.status_code == 201
    assert sub2.json()["subscription_id"] == "sub_team_002"

    team_payload = {
        "event": "subscription.charged",
        "created_at": t1 + 120,
        "payload": {
            "subscription": {
                "entity": {
                    "id": "sub_team_002",
                    "plan_id": _PLAN_TEAM_INR_M,
                    "current_end": period_end_ts,
                    "notes": {"org_id": str(org_id)},
                }
            },
            "payment": {"entity": {"id": "pay_team_2"}},
        },
    }
    raw2, sig2 = _sign_webhook(team_payload)
    wh2 = client.post(
        "/api/v1/billing/webhook",
        content=raw2,
        headers={
            "X-Razorpay-Signature": sig2,
            "X-Razorpay-Event-Id": "evt_team_2",
            "Content-Type": "application/json",
        },
    )
    assert wh2.status_code == 200
    assert wh2.json()["status"] == "processed"
    fake_rzp.cancel_subscription.assert_called_with(
        subscription_id="sub_growth_001", cancel_at_cycle_end=False
    )

    billing_team = client.get("/api/v1/billing", headers=headers).json()
    assert billing_team["effective_plan"] == "team"
    assert billing_team["razorpay_subscription_id"] == "sub_team_002"

    # 7. Only OWNER can manage billing or buy/cancel plans (Admin blocked -> 403)
    create_admin = client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "email": "admin-bill@cg.io",
            "password": "AdminPassword123!",
            "full_name": "Org Admin",
            "role": "admin",
        },
    )
    assert create_admin.status_code == 201
    admin_token = client.post(
        "/api/v1/auth/login",
        json={"email": "admin-bill@cg.io", "password": "AdminPassword123!"},
    ).json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    assert (
        client.post(
            "/api/v1/billing/subscriptions",
            headers=admin_headers,
            json={"plan": "growth", "billing_cycle": "monthly", "currency": "INR"},
        ).status_code
        == 403
    )
    assert client.post("/api/v1/billing/cancel", headers=admin_headers).status_code == 403


def test_growth_account_limit_allows_10_blocks_11_and_excludes_sample_data(
    client: TestClient,
    db_session: Session,
    aws_mocks: dict[str, object],
    monkeypatch,
) -> None:
    _configure_razorpay_settings(monkeypatch)
    fake_rzp = MagicMock()
    fake_rzp.create_subscription.return_value = {"id": "sub_limit_growth"}
    app.dependency_overrides[get_razorpay_client] = lambda: fake_rzp

    headers, org_id = _register_owner(client, "limit@cg.io", "Limit Org")

    # Seed sample account via API; it must NOT count toward the 10-account Growth limit
    sample_resp = client.post("/api/v1/accounts/sample-data", headers=headers)
    assert sample_resp.status_code == 201
    assert count_connected_aws_accounts(db_session, org_id) == 0

    # Unlock Growth via signed webhook
    client.post(
        "/api/v1/billing/subscriptions",
        headers=headers,
        json={"plan": "growth", "billing_cycle": "monthly", "currency": "INR"},
    )
    payload = {
        "event": "subscription.charged",
        "created_at": int(datetime.now(UTC).timestamp()),
        "payload": {
            "subscription": {
                "entity": {
                    "id": "sub_limit_growth",
                    "plan_id": _PLAN_GROWTH_INR_M,
                    "current_end": int((datetime.now(UTC) + timedelta(days=30)).timestamp()),
                }
            },
            "payment": {"entity": {"id": "pay_lim_1"}},
        },
    }
    raw, sig = _sign_webhook(payload)
    assert (
        client.post(
            "/api/v1/billing/webhook",
            content=raw,
            headers={
                "X-Razorpay-Signature": sig,
                "X-Razorpay-Event-Id": "evt_limit_1",
                "Content-Type": "application/json",
            },
        ).status_code
        == 200
    )

    # Connect 10 real AWS accounts -> all 10 succeed (10th allowed)
    for idx in range(1, 11):
        res = _connect_aws_account(client, aws_mocks, headers, f"Prod AWS {idx}")
        assert res["status_code"] == 200, f"Account {idx} failed: {res}"

    assert count_connected_aws_accounts(db_session, org_id) == 10

    # 11th AWS account is blocked cleanly with HTTP 402
    eleventh = _connect_aws_account(client, aws_mocks, headers, "Prod AWS 11")
    assert eleventh["status_code"] == 402
    assert "Upgrade" in str(eleventh["detail"])


def test_failed_payment_pauses_premium_cancelled_keeps_until_period_end_and_rollback_stays_open(
    client: TestClient,
    db_session: Session,
    aws_mocks: dict[str, object],
    monkeypatch,
) -> None:
    _configure_razorpay_settings(monkeypatch)
    fake_rzp = MagicMock()
    fake_rzp.create_subscription.return_value = {"id": "sub_pause_001"}
    fake_rzp.cancel_subscription.return_value = {"id": "sub_pause_001", "status": "cancelled"}
    app.dependency_overrides[get_razorpay_client] = lambda: fake_rzp

    headers, org_id = _register_owner(client, "pause@cg.io", "Pause Org")
    client.post(
        "/api/v1/billing/subscriptions",
        headers=headers,
        json={"plan": "growth", "billing_cycle": "monthly", "currency": "INR"},
    )
    now_ts = int(datetime.now(UTC).timestamp())
    future_end = now_ts + 86400 * 20
    raw_ok, sig_ok = _sign_webhook(
        {
            "event": "subscription.charged",
            "created_at": now_ts,
            "payload": {
                "subscription": {
                    "entity": {
                        "id": "sub_pause_001",
                        "plan_id": _PLAN_GROWTH_INR_M,
                        "current_end": future_end,
                    }
                },
                "payment": {"entity": {"id": "pay_pause_1"}},
            },
        }
    )
    client.post(
        "/api/v1/billing/webhook",
        content=raw_ok,
        headers={
            "X-Razorpay-Signature": sig_ok,
            "X-Razorpay-Event-Id": "evt_pause_active",
            "Content-Type": "application/json",
        },
    )

    # Connect AWS account and create an EBS volume + snapshot for rollback test
    conn = _connect_aws_account(client, aws_mocks, headers, "Rollback AWS")
    assert conn["status_code"] == 200
    acct_id = uuid.UUID(conn["account_id"])
    ec2 = boto3.client("ec2", region_name="us-east-1")
    vol = ec2.create_volume(AvailabilityZone="us-east-1a", Size=16, VolumeType="gp3")
    snap = ec2.create_snapshot(VolumeId=vol["VolumeId"], Description="pre-delete")

    finding = Finding(
        org_id=org_id,
        aws_account_id=acct_id,
        resource_id=vol["VolumeId"],
        region="us-east-1",
        resource_type="ebs_volume",
        reason="Unattached volume",
        estimated_monthly_savings_usd=1.28,
        risk_level=RiskLevel.LOW,
        recommended_action="delete_volume",
    )
    db_session.add(finding)
    db_session.flush()
    rem_job = RemediationJob(
        org_id=org_id,
        aws_account_id=acct_id,
        finding_id=finding.id,
        action_type="delete_volume",
        idempotency_key=f"rem-{finding.id}-1",
        status=RemediationStatus.SUCCEEDED,
        backup_ref={
            "snapshot_id": snap["SnapshotId"],
            "availability_zone": "us-east-1a",
            "volume_type": "gp3",
            "size_gb": 16,
        },
    )
    db_session.add(rem_job)

    sched = ScanSchedule(
        org_id=org_id,
        aws_account_id=acct_id,
        cadence=ScheduleCadence.DAILY,
        hour_utc=2,
        cron_expression="cron(0 2 * * ? *)",
        eventbridge_schedule_name=f"cg-sched-{uuid.uuid4().hex[:8]}",
        next_run_at=datetime.now(UTC) - timedelta(minutes=5),
        enabled=True,
    )
    db_session.add(sched)
    db_session.commit()

    # Cancel subscription -> keeps premium access until current_period_end
    cancel_resp = client.post("/api/v1/billing/cancel", headers=headers)
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"
    assert has_feature(db_session, org_id, Feature.SCHEDULED_SCANS) is True
    assert client.get("/api/v1/billing", headers=headers).json()["effective_plan"] == "growth"

    # Failed payment (`subscription.halted`) -> pauses premium features immediately
    raw_halt, sig_halt = _sign_webhook(
        {
            "event": "subscription.halted",
            "created_at": now_ts + 60,
            "payload": {"subscription": {"entity": {"id": "sub_pause_001"}}},
        }
    )
    client.post(
        "/api/v1/billing/webhook",
        content=raw_halt,
        headers={
            "X-Razorpay-Signature": sig_halt,
            "X-Razorpay-Event-Id": "evt_pause_halt",
            "Content-Type": "application/json",
        },
    )
    db_session.expire_all()
    assert has_feature(db_session, org_id, Feature.SCHEDULED_SCANS) is False

    # Existing schedule creation and new remediation requests are blocked with 402
    assert (
        client.post(
            "/api/v1/schedules",
            headers=headers,
            json={"aws_account_id": str(acct_id), "cadence": "daily", "hour_utc": 3},
        ).status_code
        == 402
    )
    assert (
        client.post(f"/api/v1/remediations/findings/{finding.id}/request", headers=headers).status_code
        == 402
    )

    # Background SchedulerService and Workers respect halted/downgraded entitlements
    sqs_mock = MagicMock()
    assert SchedulerService().dispatch_due_schedules(db_session, sqs_mock) == []
    assert sqs_mock.publish_scan_job.call_count == 0

    scan_job = ScanJob(
        org_id=org_id,
        aws_account_id=acct_id,
        trigger=ScanTrigger.SCHEDULED,
        status=ScanStatus.PENDING,
    )
    pending_rem = RemediationJob(
        org_id=org_id,
        aws_account_id=acct_id,
        finding_id=finding.id,
        action_type="delete_volume",
        idempotency_key=f"rem-{finding.id}-2",
        status=RemediationStatus.QUEUED,
        approved_by_user_id=None,
    )
    db_session.add_all([scan_job, pending_rem])
    db_session.commit()

    scan_worker = ScanWorker(sqs=MagicMock(), runner=MagicMock())
    res_scan = scan_worker.process_message_body(db_session, {"scan_job_id": str(scan_job.id)})
    assert res_scan is not None
    assert res_scan.status == ScanStatus.FAILED

    rem_worker = RemediationWorker(sqs=MagicMock(), runner=MagicMock())
    res_rem = rem_worker.process_message_body(
        db_session, {"remediation_job_id": str(pending_rem.id)}
    )
    assert res_rem is not None
    assert res_rem.status == RemediationStatus.FAILED

    # Rollback of an earlier succeeded remediation MUST STILL WORK after downgrade
    rb_resp = client.post(f"/api/v1/remediations/{rem_job.id}/rollback", headers=headers)
    assert rb_resp.status_code == 200, rb_resp.text
    assert rb_resp.json()["status"] == "rolled_back"


def test_live_sync_unlocks_growth_and_support_queries_route_to_support_email(
    client: TestClient,
    monkeypatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_live_test_123")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "rzp_live_secret_456")
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", _TEST_WEBHOOK_SECRET)
    monkeypatch.setattr(settings, "RAZORPAY_TEST_MODE_ONLY", False)
    monkeypatch.setattr(settings, "RAZORPAY_PLAN_ID_GROWTH_MONTHLY_INR", _PLAN_GROWTH_INR_M)
    monkeypatch.setattr(settings, "BILLING_SUPPORT_EMAIL", "support@saveyourcred.com")

    fake_rzp = MagicMock()
    fake_rzp.create_subscription.return_value = {"id": "sub_live_sync_1"}
    fake_rzp.fetch_subscription.side_effect = [
        {
            "id": "sub_live_sync_1",
            "status": "created",
            "paid_count": 0,
            "plan_id": _PLAN_GROWTH_INR_M,
        },
        {
            "id": "sub_live_sync_1",
            "status": "active",
            "paid_count": 1,
            "plan_id": _PLAN_GROWTH_INR_M,
            "current_end": int((datetime.now(UTC) + timedelta(days=30)).timestamp()),
        },
    ]
    app.dependency_overrides[get_razorpay_client] = lambda: fake_rzp

    headers, _org_id = _register_owner(client, "liveowner@cg.io", "Live Money Org")

    # Live key allowed when RAZORPAY_TEST_MODE_ONLY=False
    sub = client.post(
        "/api/v1/billing/subscriptions",
        headers=headers,
        json={"plan": "growth", "billing_cycle": "monthly", "currency": "INR"},
    )
    assert sub.status_code == 201
    assert sub.json()["key_id"] == "rzp_live_test_123"

    # Unpaid subscription stays Starter on sync
    sync_unpaid = client.post("/api/v1/billing/sync", headers=headers)
    assert sync_unpaid.status_code == 200
    assert sync_unpaid.json()["unlocked"] is False
    assert sync_unpaid.json()["effective_plan"] == "starter"

    # Paid live subscription unlocks Growth (10 accounts) even before webhook arrives
    sync_paid = client.post("/api/v1/billing/sync", headers=headers)
    assert sync_paid.status_code == 200
    assert sync_paid.json()["unlocked"] is True
    assert sync_paid.json()["effective_plan"] == "growth"

    billing = client.get("/api/v1/billing", headers=headers).json()
    assert billing["effective_plan"] == "growth"
    assert billing["account_limit"] == 10
    assert billing["support_email"] == "support@saveyourcred.com"

    # Submitting a payment support query sends email to support@saveyourcred.com and stores status
    email_mock = MagicMock(return_value="sent")
    monkeypatch.setattr("app.api.v1.billing.send_billing_support_email", email_mock)

    created = client.post(
        "/api/v1/billing/support-queries",
        headers=headers,
        json={
            "category": "payment_failed",
            "subject": "UPI charge deducted twice",
            "message": "My UPI payment succeeded on bank app but billing page took a moment.",
            "razorpay_payment_id": "pay_live_98765",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "open"
    assert body["email_delivery_status"] == "sent"
    assert body["support_email"] == "support@saveyourcred.com"
    assert body["razorpay_payment_id"] == "pay_live_98765"
    assert body["plan_at_submission"] == "growth"

    email_mock.assert_called_once()
    assert email_mock.call_args.kwargs["to_email"] == "support@saveyourcred.com"
    assert email_mock.call_args.kwargs["reply_to"] == "liveowner@cg.io"

    listed = client.get("/api/v1/billing/support-queries", headers=headers)
    assert listed.status_code == 200
    items = listed.json()
    assert len(items) == 1
    assert items[0]["id"] == body["id"]
    assert items[0]["status"] == "open"
    assert items[0]["subject"] == "UPI charge deducted twice"


def test_lifecycle_grace_period_renewal_duplicate_and_isolation_in_test_mode(
    client: TestClient,
    db_session: Session,
    aws_mocks: dict[str, object],
    monkeypatch,
) -> None:
    _configure_razorpay_settings(monkeypatch)
    fake_rzp = MagicMock()
    fake_rzp.create_subscription.side_effect = [
        {"id": "sub_closed_first"},
        {"id": "sub_browser_closed"},
        {"id": "sub_user_b"},
    ]
    fake_rzp.cancel_subscription.return_value = {"status": "cancelled"}
    app.dependency_overrides[get_razorpay_client] = lambda: fake_rzp

    # Live key must be blocked in RAZORPAY_TEST_MODE_ONLY=True
    settings = get_settings()
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_live_forbidden")
    headers_a, org_a_id = _register_owner(client, "ownera@cg.io", "Org A")
    blocked_live = client.post(
        "/api/v1/billing/subscriptions",
        headers=headers_a,
        json={"plan": "growth", "billing_cycle": "monthly", "currency": "INR"},
    )
    assert blocked_live.status_code == 400
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", _TEST_KEY_ID)

    # 1. Public plans endpoint exposes canonical pricing without auth
    pub_plans = client.get("/api/v1/billing/plans")
    assert pub_plans.status_code == 200
    assert [p["plan"] for p in pub_plans.json()] == ["starter", "growth", "team"]

    # 2. Free user calling every paid API route directly gets HTTP 402
    conn = _connect_aws_account(client, aws_mocks, headers_a, "Free Tier AWS")
    assert conn["status_code"] == 200
    acct_id = conn["account_id"]

    assert (
        client.post(
            "/api/v1/schedules",
            headers=headers_a,
            json={"aws_account_id": acct_id, "cadence": "daily", "hour_utc": 1},
        ).status_code
        == 402
    )
    assert (
        client.post(
            "/api/v1/notifications",
            headers=headers_a,
            json={
                "name": "Free Blocked Slack",
                "channel_type": "slack",
                "target": "https://hooks.slack.com/services/T00/B00/FREE",
            },
        ).status_code
        == 402
    )
    assert (
        client.post(
            "/api/v1/remediations/evaluate",
            headers=headers_a,
            json={"aws_account_id": acct_id},
        ).status_code
        == 402
    )
    assert (
        client.put(
            "/api/v1/policies/delete_volume",
            headers=headers_a,
            json={"mode": "auto"},
        ).status_code
        == 402
    )
    assert (
        client.put(
            f"/api/v1/accounts/{acct_id}/attribution/settings",
            headers=headers_a,
            json={"tag_keys": ["Owner"], "cost_explorer_enabled": True},
        ).status_code
        == 402
    )
    assert (
        client.post(
            f"/api/v1/accounts/{acct_id}/attribution/send-digest",
            headers=headers_a,
        ).status_code
        == 402
    )
    assert (
        client.post(
            "/api/v1/users",
            headers=headers_a,
            json={
                "email": "invite@cg.io",
                "password": "StrongPassword123!",
                "full_name": "Viewer",
                "role": "viewer",
            },
        ).status_code
        == 402
    )

    # 3. Closed checkout without paying -> stays Starter
    sub1 = client.post(
        "/api/v1/billing/subscriptions",
        headers=headers_a,
        json={"plan": "growth", "billing_cycle": "monthly", "currency": "INR"},
    )
    assert sub1.status_code == 201
    assert client.get("/api/v1/billing", headers=headers_a).json()["effective_plan"] == "starter"

    # 4. Browser closed after paying (no /verify call; webhook alone activates Growth)
    sub2 = client.post(
        "/api/v1/billing/subscriptions",
        headers=headers_a,
        json={"plan": "growth", "billing_cycle": "monthly", "currency": "INR"},
    )
    assert sub2.status_code == 201
    base_ts = int(datetime.now(UTC).timestamp())
    period_end_1 = base_ts + 86400 * 30
    raw_act, sig_act = _sign_webhook(
        {
            "event": "subscription.activated",
            "created_at": base_ts,
            "payload": {
                "subscription": {
                    "entity": {
                        "id": "sub_browser_closed",
                        "plan_id": _PLAN_GROWTH_INR_M,
                        "current_end": period_end_1,
                        "notes": {"org_id": str(org_a_id)},
                    }
                }
            },
        }
    )
    act_resp = client.post(
        "/api/v1/billing/webhook",
        content=raw_act,
        headers={
            "X-Razorpay-Signature": sig_act,
            "X-Razorpay-Event-Id": "evt_browser_closed_act",
            "Content-Type": "application/json",
        },
    )
    assert act_resp.status_code == 200
    assert client.get("/api/v1/billing", headers=headers_a).json()["effective_plan"] == "growth"

    # 5. Duplicate active subscription on same plan & cycle is rejected (409)
    dup_sub = client.post(
        "/api/v1/billing/subscriptions",
        headers=headers_a,
        json={"plan": "growth", "billing_cycle": "monthly", "currency": "INR"},
    )
    assert dup_sub.status_code == 409

    # 6. Cross-org isolation: User B cannot verify or touch Org A's subscription
    headers_b, _org_b_id = _register_owner(client, "ownerb@cg.io", "Org B")
    client.post(
        "/api/v1/billing/subscriptions",
        headers=headers_b,
        json={"plan": "growth", "billing_cycle": "monthly", "currency": "INR"},
    )
    cross_verify = client.post(
        "/api/v1/billing/verify",
        headers=headers_b,
        json={
            "razorpay_payment_id": "pay_steal_1",
            "razorpay_subscription_id": "sub_browser_closed",
            "razorpay_signature": _sign_checkout("pay_steal_1", "sub_browser_closed"),
        },
    )
    assert cross_verify.status_code == 400

    # 7. Failed renewal (`subscription.pending`) gives 3-day grace window, then downgrades to Free
    fail_ts = base_ts + 60
    raw_pend, sig_pend = _sign_webhook(
        {
            "event": "subscription.pending",
            "created_at": fail_ts,
            "payload": {"subscription": {"entity": {"id": "sub_browser_closed"}}},
        }
    )
    pend_resp = client.post(
        "/api/v1/billing/webhook",
        content=raw_pend,
        headers={
            "X-Razorpay-Signature": sig_pend,
            "X-Razorpay-Event-Id": "evt_pending_grace",
            "Content-Type": "application/json",
        },
    )
    assert pend_resp.status_code == 200
    assert client.get("/api/v1/billing", headers=headers_a).json()["effective_plan"] == "growth"

    org_a = db_session.get(Organization, org_a_id)
    assert org_a is not None
    db_session.refresh(org_a)
    assert org_a.grace_period_ends_at is not None
    assert resolve_effective_tier(org_a, now=datetime.now(UTC) + timedelta(days=2)) == PlanTier.GROWTH
    assert resolve_effective_tier(org_a, now=datetime.now(UTC) + timedelta(days=4)) == PlanTier.STARTER

    # 8. Renewal (`subscription.charged`) clears grace window and extends current_period_end
    renew_ts = fail_ts + 120
    period_end_2 = base_ts + 86400 * 60
    raw_renew, sig_renew = _sign_webhook(
        {
            "event": "subscription.charged",
            "created_at": renew_ts,
            "payload": {
                "subscription": {
                    "entity": {
                        "id": "sub_browser_closed",
                        "plan_id": _PLAN_GROWTH_INR_M,
                        "current_end": period_end_2,
                    }
                },
                "payment": {"entity": {"id": "pay_renew_1"}},
            },
        }
    )
    renew_resp = client.post(
        "/api/v1/billing/webhook",
        content=raw_renew,
        headers={
            "X-Razorpay-Signature": sig_renew,
            "X-Razorpay-Event-Id": "evt_renew_ok",
            "Content-Type": "application/json",
        },
    )
    assert renew_resp.status_code == 200
    db_session.expire_all()
    org_a = db_session.get(Organization, org_a_id)
    assert org_a is not None
    assert org_a.subscription_status == "active"
    assert org_a.grace_period_ends_at is None
    assert resolve_effective_tier(org_a, now=datetime.now(UTC) + timedelta(days=45)) == PlanTier.GROWTH
    assert resolve_effective_tier(org_a, now=datetime.now(UTC) + timedelta(days=61)) == PlanTier.STARTER


def test_account_credits_persist_across_disconnect_and_relogin_for_all_plans(
    client: TestClient,
    db_session: Session,
    aws_mocks: dict[str, object],
    monkeypatch,
) -> None:
    _configure_razorpay_settings(monkeypatch)
    fake_rzp = MagicMock()
    fake_rzp.create_subscription.return_value = {"id": "sub_credit_persist"}
    app.dependency_overrides[get_razorpay_client] = lambda: fake_rzp

    headers, org_id = _register_owner(client, "credit-persist@cg.io", "Credit Persist Org")

    # Stale pending account created before exhausting quota (to test bypass prevention too)
    stale_pending = client.post(
        "/api/v1/accounts/onboarding",
        headers=headers,
        json={"name": "Stale Pending Account"},
    )
    assert stale_pending.status_code == 201
    stale_pending_id = stale_pending.json()["account_id"]

    # First connection fails verification (error state) -> does NOT burn Starter credit prematurely
    from botocore.exceptions import ClientError

    from app.api.deps import get_sts_service
    from app.services.aws_sts import AwsStsService

    failing_sts = MagicMock()
    failing_sts.assume_role.side_effect = ClientError(
        error_response={"Error": {"Code": "AccessDenied", "Message": "Access denied"}},
        operation_name="AssumeRole",
    )
    app.dependency_overrides[get_sts_service] = lambda: AwsStsService(sts_client=failing_sts)
    try:
        fail_conn = client.post(
            f"/api/v1/accounts/{stale_pending_id}/connect",
            headers=headers,
            json={"role_arn": "arn:aws:iam::123456789012:role/DoesNotExistYet"},
        )
    finally:
        app.dependency_overrides.pop(get_sts_service, None)
    assert fail_conn.status_code == 200
    assert fail_conn.json()["status"] == "error"
    assert count_connected_aws_accounts(db_session, org_id) == 0

    # Connect a real AWS account on Starter (consumes 1/1 credit)
    first_conn = _connect_aws_account(client, aws_mocks, headers, "Starter Real AWS")
    assert first_conn["status_code"] == 200
    first_acct_id = first_conn["account_id"]
    assert count_connected_aws_accounts(db_session, org_id) == 1

    # Re-verifying the same connected account must NOT double-charge or block itself
    reverify = client.post(f"/api/v1/accounts/{first_acct_id}/verify", headers=headers)
    assert reverify.status_code == 200
    assert count_connected_aws_accounts(db_session, org_id) == 1

    # Disconnect the AWS account -> credit remains consumed (still 1/1)
    del_resp = client.delete(f"/api/v1/accounts/{first_acct_id}", headers=headers)
    assert del_resp.status_code == 204
    db_session.expire_all()
    assert count_connected_aws_accounts(db_session, org_id) == 1

    # Logout and re-login -> quota remains 1/1 and cannot start or connect another account
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    relogin = client.post(
        "/api/v1/auth/login",
        json={"email": "credit-persist@cg.io", "password": "StrongPassword123!"},
    )
    assert relogin.status_code == 200
    new_headers = {"Authorization": f"Bearer {relogin.json()['access_token']}"}

    billing_after_login = client.get("/api/v1/billing", headers=new_headers).json()
    assert billing_after_login["accounts_used"] == 1
    assert billing_after_login["account_limit"] == 1

    blocked_onboarding = client.post(
        "/api/v1/accounts/onboarding",
        headers=new_headers,
        json={"name": "Second Starter Attempt"},
    )
    assert blocked_onboarding.status_code == 402

    # Even attempting to verify the pre-existing stale pending account is blocked (402)
    ext_id = stale_pending.json()["external_id"]
    role_arn = _create_iam_role(aws_mocks["iam"], f"BypassRole{stale_pending_id[:6]}", ext_id)
    blocked_bypass = client.post(
        f"/api/v1/accounts/{stale_pending_id}/connect",
        headers=new_headers,
        json={"role_arn": role_arn},
    )
    assert blocked_bypass.status_code == 402

    # Upgrade to Growth -> carried-over 1/10 used, leaving 9 remaining Growth credits
    client.post(
        "/api/v1/billing/subscriptions",
        headers=new_headers,
        json={"plan": "growth", "billing_cycle": "monthly", "currency": "INR"},
    )
    raw, sig = _sign_webhook(
        {
            "event": "subscription.activated",
            "created_at": int(datetime.now(UTC).timestamp()),
            "payload": {
                "subscription": {
                    "entity": {
                        "id": "sub_credit_persist",
                        "plan_id": _PLAN_GROWTH_INR_M,
                        "current_end": int((datetime.now(UTC) + timedelta(days=30)).timestamp()),
                    }
                }
            },
        }
    )
    assert (
        client.post(
            "/api/v1/billing/webhook",
            content=raw,
            headers={
                "X-Razorpay-Signature": sig,
                "X-Razorpay-Event-Id": "evt_credit_persist_growth",
                "Content-Type": "application/json",
            },
        ).status_code
        == 200
    )

    # Connect remaining 9 Growth accounts (total 10), disconnecting each right after connecting
    for idx in range(2, 11):
        res = _connect_aws_account(client, aws_mocks, new_headers, f"Growth Account {idx}")
        assert res["status_code"] == 200, f"Growth account {idx} failed: {res}"
        assert (
            client.delete(f"/api/v1/accounts/{res['account_id']}", headers=new_headers).status_code
            == 204
        )

    assert count_connected_aws_accounts(db_session, org_id) == 10
    eleventh = _connect_aws_account(client, aws_mocks, new_headers, "Growth Account 11")
    assert eleventh["status_code"] == 402


def test_runtime_schema_backfill_is_idempotent_on_restart() -> None:
    import sqlalchemy as sa

    from app.main import _ensure_runtime_schema_columns

    eng = sa.create_engine("sqlite:///:memory:")
    with eng.begin() as conn:
        conn.execute(
            sa.text(
                "CREATE TABLE organizations ("
                "id TEXT PRIMARY KEY, name TEXT NOT NULL, plan TEXT NOT NULL, "
                "subscription_status TEXT NOT NULL)"
            )
        )
        conn.execute(
            sa.text(
                "CREATE TABLE aws_accounts ("
                "id TEXT PRIMARY KEY, org_id TEXT NOT NULL, name TEXT NOT NULL, "
                "aws_account_id TEXT, status TEXT NOT NULL)"
            )
        )
        conn.execute(
            sa.text("INSERT INTO organizations VALUES ('o1', 'Org 1', 'starter', 'free')")
        )
        conn.execute(
            sa.text(
                "INSERT INTO aws_accounts VALUES "
                "('a1', 'o1', 'Prod', '111122223333', 'connected'), "
                "('a2', 'o1', 'Sample Sandbox AWS (Demo)', '000000000999', 'connected')"
            )
        )

    _ensure_runtime_schema_columns(eng)

    with eng.begin() as conn:
        assert (
            conn.execute(
                sa.text("SELECT account_credits_used FROM organizations WHERE id = 'o1'")
            ).scalar()
            == 1
        )
        # Simulate user disconnecting their connected AWS account, then app restarting
        conn.execute(sa.text("DELETE FROM aws_accounts WHERE id = 'a1'"))

    _ensure_runtime_schema_columns(eng)

    with eng.connect() as conn:
        assert (
            conn.execute(
                sa.text("SELECT account_credits_used FROM organizations WHERE id = 'o1'")
            ).scalar()
            == 1
        )


