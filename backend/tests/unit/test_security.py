import jwt
import pytest

from app.core.logging import redact_secrets
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_external_id,
    hash_password,
    hash_token,
    verify_password,
)
from app.services.aws_sts import build_launch_stack_url, extract_account_id_from_arn


def test_argon2_password_hash_and_verify() -> None:
    hashed = hash_password("SuperSecretPassword123!")
    assert hashed.startswith("$argon2")
    assert verify_password("SuperSecretPassword123!", hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_jwt_access_and_refresh_type_enforcement() -> None:
    access = create_access_token(subject="user-1", org_id="org-1", role="owner")
    claims = decode_token(access, expected_type="access")
    assert claims["sub"] == "user-1"
    assert claims["org_id"] == "org-1"
    assert claims["role"] == "owner"

    with pytest.raises(jwt.InvalidTokenError):
        decode_token(access, expected_type="refresh")

    refresh, jti, family_id, _ = create_refresh_token(subject="user-1", org_id="org-1")
    r_claims = decode_token(refresh, expected_type="refresh")
    assert r_claims["jti"] == jti
    assert r_claims["family_id"] == family_id
    assert len(hash_token(refresh)) == 64


def test_external_id_generation_is_unique_and_prefixed() -> None:
    ids = {generate_external_id() for _ in range(50)}
    assert len(ids) == 50
    for ext_id in ids:
        assert ext_id.startswith("cg-ext-")
        assert len(ext_id) >= 32


def test_extract_account_id_from_arn() -> None:
    assert (
        extract_account_id_from_arn("arn:aws:iam::123456789012:role/CostGuardScanRole")
        == "123456789012"
    )
    assert (
        extract_account_id_from_arn("arn:aws:iam::123456789012:role/team/CostGuardScanRole")
        == "123456789012"
    )
    with pytest.raises(ValueError):
        extract_account_id_from_arn("arn:aws:iam::123:role/Bad")
    with pytest.raises(ValueError):
        extract_account_id_from_arn("not-an-arn")


def test_launch_stack_url_contains_expected_params() -> None:
    url = build_launch_stack_url(external_id="cg-ext-sample-123456", enable_remediation=True)
    assert "console.aws.amazon.com/cloudformation/home" in url
    assert "param_ExternalId=cg-ext-sample-123456" in url
    assert "param_EnableRemediationRole=true" in url


def test_secret_redaction_masks_tokens_and_aws_keys() -> None:
    raw = "Bearer eyJabc.def.ghi SecretAccessKey=mysecret cg-ext-abcdef123456"
    masked = redact_secrets(raw)
    assert "eyJabc" not in masked
    assert "mysecret" not in masked
    assert "cg-ext-abcdef123456" not in masked
