import os
from collections.abc import Generator

import boto3
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-at-least-32-bytes-long")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
os.environ.setdefault("AWS_REGION", "us-east-1")
os.environ.pop("AWS_PROFILE", None)
os.environ.setdefault("SCAN_ASYNC_ENABLED", "false")
os.environ.setdefault("SQS_SCAN_QUEUE_URL", "")
os.environ.setdefault("SQS_REMEDIATION_QUEUE_URL", "")
os.environ.setdefault("SQS_ATTRIBUTION_QUEUE_URL", "")
os.environ.setdefault("CLOUDTRAIL_LOOKUP_MIN_INTERVAL_SECONDS", "0")
os.environ.setdefault("NOTIFICATIONS_ENABLED", "true")
os.environ.pop("AWS_ENDPOINT_URL", None)

from app.api.deps import (  # noqa: E402
    get_attribution_service,
    get_kms_service,
    get_pricing_service,
    get_sts_service,
)
from app.core.middleware import limiter  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.attribution import CostAttributionService  # noqa: E402
from app.services.aws_sts import AwsStsService  # noqa: E402
from app.services.cache import api_cache  # noqa: E402
from app.services.kms import KmsEncryptionService  # noqa: E402
from app.services.pricing import PricingService  # noqa: E402


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def aws_mocks() -> Generator[dict[str, object], None, None]:
    with mock_aws():
        kms_client = boto3.client("kms", region_name="us-east-1")
        key = kms_client.create_key(Description="CostGuard test KMS key")
        key_id = key["KeyMetadata"]["KeyId"]
        kms_client.create_alias(AliasName="alias/costguard-data-key", TargetKeyId=key_id)

        iam_client = boto3.client("iam", region_name="us-east-1")
        sts_client = boto3.client("sts", region_name="us-east-1")

        yield {
            "kms": kms_client,
            "iam": iam_client,
            "sts": sts_client,
            "key_id": key_id,
        }


@pytest.fixture()
def client(
    db_session: Session,
    aws_mocks: dict[str, object],
) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    def _override_kms() -> KmsEncryptionService:
        return KmsEncryptionService(
            kms_client=aws_mocks["kms"],
            key_id="alias/costguard-data-key",
        )

    def _override_sts() -> AwsStsService:
        return AwsStsService(sts_client=aws_mocks["sts"])

    def _override_pricing() -> PricingService:
        return PricingService(enable_remote_api=False)

    def _override_attribution() -> CostAttributionService:
        return CostAttributionService(
            kms=_override_kms(),
            sts=_override_sts(),
            pricing=_override_pricing(),
        )

    api_cache.clear()
    limiter.enabled = False
    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_kms_service] = _override_kms
    app.dependency_overrides[get_sts_service] = _override_sts
    app.dependency_overrides[get_pricing_service] = _override_pricing
    app.dependency_overrides[get_attribution_service] = _override_attribution

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    api_cache.clear()
    limiter.enabled = True
