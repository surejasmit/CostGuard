from fastapi.testclient import TestClient

from app.services.auth_emails import get_dev_outbox


def _register_owner(
    client: TestClient, email: str = "owner@acme.io", org: str = "Acme Corp"
) -> dict:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Acme Owner",
            "organization_name": org,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_health_and_security_headers(client: TestClient) -> None:
    live = client.get("/api/v1/health/live")
    assert live.status_code == 200
    assert live.json() == {"status": "ok"}
    assert live.headers["X-Content-Type-Options"] == "nosniff"
    assert live.headers["X-Frame-Options"] == "DENY"
    assert "X-Request-ID" in live.headers

    ready = client.get("/api/v1/health/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready"}


def test_auth_lifecycle_and_refresh_reuse_revocation(client: TestClient) -> None:
    tokens = _register_owner(client)
    access = tokens["access_token"]
    refresh = tokens["refresh_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200
    assert me.json()["role"] == "owner"
    assert me.json()["email"] == "owner@acme.io"

    # Refresh rotates the refresh token
    rotated = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert rotated.status_code == 200
    new_refresh = rotated.json()["refresh_token"]
    assert new_refresh != refresh

    # Reusing the old refresh token triggers family revocation
    reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert reuse.status_code == 401

    # Newly issued token in the same family is now also revoked
    revoked_new = client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
    assert revoked_new.status_code == 401

    # Login issues a fresh valid pair and logout revokes it
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@acme.io", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    outbox = get_dev_outbox("owner@acme.io")
    assert len(outbox) >= 2
    assert outbox[0]["subject"] == "New sign-in to your Cloudora account"
    assert any("Verify your email" in item["subject"] for item in outbox)
    l_access = login.json()["access_token"]
    l_refresh = login.json()["refresh_token"]

    logout = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": l_refresh},
        headers={"Authorization": f"Bearer {l_access}"},
    )
    assert logout.status_code == 204
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": l_refresh}).status_code == 401


def test_rbac_enforcement_across_roles(client: TestClient, db_session) -> None:
    import uuid

    from app.models.organization import PlanTier
    from app.services.entitlements import require_test_org_plan

    owner_tokens = _register_owner(client)
    owner_headers = {"Authorization": f"Bearer {owner_tokens['access_token']}"}
    org_id = uuid.UUID(client.get("/api/v1/auth/me", headers=owner_headers).json()["org_id"])
    require_test_org_plan(db_session, org_id, PlanTier.TEAM)
    db_session.commit()

    # Owner creates a viewer and an admin
    viewer_resp = client.post(
        "/api/v1/users",
        headers=owner_headers,
        json={
            "email": "viewer@acme.io",
            "password": "ViewerPassword123!",
            "full_name": "View Only",
            "role": "viewer",
        },
    )
    assert viewer_resp.status_code == 201

    admin_resp = client.post(
        "/api/v1/users",
        headers=owner_headers,
        json={
            "email": "admin@acme.io",
            "password": "AdminPassword123!",
            "full_name": "Org Admin",
            "role": "admin",
        },
    )
    assert admin_resp.status_code == 201

    viewer_login = client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@acme.io", "password": "ViewerPassword123!"},
    ).json()
    viewer_headers = {"Authorization": f"Bearer {viewer_login['access_token']}"}

    # Viewer can read accounts, cannot initiate onboarding or list users
    assert client.get("/api/v1/accounts", headers=viewer_headers).status_code == 200
    assert (
        client.post(
            "/api/v1/accounts/onboarding",
            headers=viewer_headers,
            json={"name": "Blocked"},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/users", headers=viewer_headers).status_code == 403

    # Admin cannot escalate or create an owner
    admin_login = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@acme.io", "password": "AdminPassword123!"},
    ).json()
    admin_headers = {"Authorization": f"Bearer {admin_login['access_token']}"}

    assert (
        client.post(
            "/api/v1/users",
            headers=admin_headers,
            json={
                "email": "second-owner@acme.io",
                "password": "OwnerPassword123!",
                "full_name": "Illegal Owner",
                "role": "owner",
            },
        ).status_code
        == 403
    )

    # Owner can promote viewer to admin
    promote = client.patch(
        f"/api/v1/users/{viewer_resp.json()['id']}/role",
        headers=owner_headers,
        json={"role": "admin"},
    )
    assert promote.status_code == 200
    assert promote.json()["role"] == "admin"
