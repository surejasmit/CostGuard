from fastapi.testclient import TestClient

from app.services.auth_emails import get_dev_outbox


def test_cookie_auth_csrf_lockout_verify_and_password_reset(client: TestClient) -> None:
    email = "sec-cookie@costguard.io"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Cookie User",
            "organization_name": "Security Org",
        },
    )
    assert reg.status_code == 201
    assert "cg_access_token" in client.cookies
    assert "cg_csrf_token" in client.cookies

    # Cookie-authenticated GET works without Authorization header
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email_verified"] is False

    # Cookie-authenticated unsafe POST without X-CSRF-Token is blocked with 403
    csrf_blocked = client.post("/api/v1/accounts/sample-data")
    assert csrf_blocked.status_code == 403

    # Cookie-authenticated POST WITH matching X-CSRF-Token succeeds
    csrf = client.cookies["cg_csrf_token"]
    sample = client.post("/api/v1/accounts/sample-data", headers={"X-CSRF-Token": csrf})
    assert sample.status_code == 201, sample.text
    acct_id = sample.json()["id"]
    assert sample.json()["aws_account_id"] == "000000000999"

    # Overview scoped by sample account returns seeded $184.45/mo waste
    ov = client.get(f"/api/v1/dashboard/overview?aws_account_id={acct_id}")
    assert ov.status_code == 200
    assert float(ov.json()["total_monthly_waste_usd"]) == 184.45

    # Theme preference persists cleanly
    pref = client.patch(
        "/api/v1/auth/preferences",
        headers={"X-CSRF-Token": csrf},
        json={"theme_preference": "dark"},
    )
    assert pref.status_code == 200
    assert pref.json()["theme_preference"] == "dark"

    # Verify email using token emitted to dev outbox
    outbox = get_dev_outbox(email=email)
    assert len(outbox) >= 1
    verify_url = outbox[0]["action_url"]
    verify_token = verify_url.split("token=")[-1]
    ver = client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert ver.status_code == 200
    assert client.get("/api/v1/auth/me").json()["email_verified"] is True

    # Re-opening the same valid verification link stays idempotent (no spurious 400)
    ver_again = client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert ver_again.status_code == 200
    assert ver_again.json()["status"] == "verified"

    # Logout clears session & cookies
    out = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert out.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401

    # Wrong password returns generic error & locks after 5 attempts
    for idx in range(4):
        bad = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "WrongPassword123!"},
        )
        assert bad.status_code == 401, f"Attempt {idx + 1} expected 401, got {bad.status_code}"
        assert bad.json()["detail"] == "Invalid email or password"

    locked = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "WrongPassword123!"},
    )
    assert locked.status_code == 429

    # Forgot password (non-enumerating for unknown email too) -> reset clears lockout
    nonexistent = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@costguard.io"})
    assert nonexistent.status_code == 200
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert forgot.status_code == 200
    assert nonexistent.json() == forgot.json()

    reset_url = get_dev_outbox(email=email)[0]["action_url"]
    reset_token = reset_url.split("token=")[-1]
    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "BrandNewPassword#2026"},
    )
    assert reset.status_code == 200

    # New password works immediately and resets lockout
    ok_login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "BrandNewPassword#2026", "remember_me": True},
    )
    assert ok_login.status_code == 200


def test_signup_with_auto_login_false_requires_explicit_login(client: TestClient) -> None:
    email = "explicit-signin@costguard.io"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Explicit User",
            "organization_name": "Explicit Org",
            "auto_login": False,
        },
    )
    assert reg.status_code == 201
    assert reg.json()["access_token"] == ""
    assert "cg_access_token" not in client.cookies
    # Must NOT have dashboard/session access before logging in with email & password
    assert client.get("/api/v1/auth/me").status_code == 401

    # Public resend verification email endpoint works cleanly before login
    resend = client.post("/api/v1/auth/resend-verification-email", json={"email": email})
    assert resend.status_code == 200
    assert len(get_dev_outbox(email=email)) >= 2

    # Logging in with email & password unlocks session
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    assert "cg_access_token" in client.cookies
    assert client.get("/api/v1/auth/me").status_code == 200
