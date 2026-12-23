import base64
from typing import Any

import boto3

from app.core.config import get_settings
from app.services.cache import api_cache, hash_cache_key


def _build_boto_kwargs() -> dict[str, Any]:
    settings = get_settings()
    kwargs: dict[str, Any] = {"region_name": settings.AWS_REGION}
    if settings.AWS_ENDPOINT_URL:
        kwargs["endpoint_url"] = settings.AWS_ENDPOINT_URL
    if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
        kwargs["aws_access_key_id"] = settings.AWS_ACCESS_KEY_ID
        kwargs["aws_secret_access_key"] = settings.AWS_SECRET_ACCESS_KEY
    return kwargs


def _build_boto_session() -> boto3.Session:
    settings = get_settings()
    if settings.AWS_PROFILE and not (settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY):
        return boto3.Session(profile_name=settings.AWS_PROFILE, region_name=settings.AWS_REGION)
    return boto3.Session(
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        region_name=settings.AWS_REGION,
    )


class KmsEncryptionService:
    """Encrypts and decrypts sensitive customer account metadata using AWS KMS."""

    def __init__(self, kms_client: Any | None = None, key_id: str | None = None) -> None:
        settings = get_settings()
        self._injected_client = kms_client
        self._lazy_client: Any | None = None
        self._key_id = key_id or settings.KMS_KEY_ALIAS

    @property
    def _client(self) -> Any:
        if self._injected_client is not None:
            return self._injected_client
        if self._lazy_client is None:
            settings = get_settings()
            kwargs: dict[str, Any] = {"region_name": settings.AWS_REGION}
            if settings.AWS_ENDPOINT_URL:
                kwargs["endpoint_url"] = settings.AWS_ENDPOINT_URL
            self._lazy_client = _build_boto_session().client("kms", **kwargs)
        return self._lazy_client

    def encrypt(self, plaintext: str, context: dict[str, str] | None = None) -> str:
        params: dict[str, Any] = {
            "KeyId": self._key_id,
            "Plaintext": plaintext.encode("utf-8"),
        }
        if context:
            params["EncryptionContext"] = context
        response = self._client.encrypt(**params)
        ciphertext_blob: bytes = response["CiphertextBlob"]
        return base64.b64encode(ciphertext_blob).decode("ascii")

    def decrypt(self, ciphertext_b64: str, context: dict[str, str] | None = None) -> str:
        ctx_items = tuple(sorted(context.items())) if context else ()
        cache_key = f"kms:{hash_cache_key(self._key_id, ciphertext_b64, ctx_items)}"
        cached = api_cache.get(cache_key)
        if cached is not None:
            return str(cached)

        params: dict[str, Any] = {
            "CiphertextBlob": base64.b64decode(ciphertext_b64.encode("ascii")),
        }
        if context:
            params["EncryptionContext"] = context
        response = self._client.decrypt(**params)
        plaintext = response["Plaintext"].decode("utf-8")
        api_cache.set(cache_key, plaintext, ttl_seconds=300.0)
        return plaintext
