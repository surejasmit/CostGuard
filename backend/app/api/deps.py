import hmac
import uuid
from collections.abc import Callable

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db.session import get_db
from app.models.user import User, UserRole
from app.services.attribution import CostAttributionService
from app.services.aws_sts import AwsStsService
from app.services.cache import api_cache
from app.services.kms import KmsEncryptionService
from app.services.notifications import NotificationService
from app.services.owner_digest import OwnerDigestService
from app.services.pricing import PricingService
from app.services.remediation_runner import RemediationRunnerService
from app.services.scan_runner import ScanRunnerService
from app.services.scheduler import SchedulerService
from app.services.sqs_queue import SqsQueueService

bearer_scheme = HTTPBearer(auto_error=False)
_pricing_service = PricingService()

ACCESS_COOKIE_NAME = "cg_access_token"
REFRESH_COOKIE_NAME = "cg_refresh_token"
CSRF_COOKIE_NAME = "cg_csrf_token"
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def verify_csrf_token(request: Request) -> None:
    """Enforce Double-Submit CSRF validation for state-changing cookie-authenticated requests."""
    if request.method in _SAFE_METHODS:
        return
    csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
    csrf_header = request.headers.get("X-CSRF-Token")
    if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed. Refresh the page and retry.",
        )


def get_kms_service() -> KmsEncryptionService:
    return KmsEncryptionService()


def get_sts_service() -> AwsStsService:
    return AwsStsService()


def get_pricing_service() -> PricingService:
    return _pricing_service


def get_sqs_service() -> SqsQueueService:
    return SqsQueueService()


def get_notification_service(
    kms: KmsEncryptionService = Depends(get_kms_service),
) -> NotificationService:
    return NotificationService(kms=kms)


def get_scheduler_service(
    notifications: NotificationService = Depends(get_notification_service),
) -> SchedulerService:
    return SchedulerService(notifications=notifications)


def get_owner_digest_service(
    notifications: NotificationService = Depends(get_notification_service),
) -> OwnerDigestService:
    return OwnerDigestService(notifications=notifications)


def get_scan_runner(
    kms: KmsEncryptionService = Depends(get_kms_service),
    sts: AwsStsService = Depends(get_sts_service),
    pricing: PricingService = Depends(get_pricing_service),
    notifications: NotificationService = Depends(get_notification_service),
    sqs: SqsQueueService = Depends(get_sqs_service),
) -> ScanRunnerService:
    return ScanRunnerService(
        kms=kms,
        sts=sts,
        pricing=pricing,
        notifications=notifications,
        sqs=sqs,
    )


def get_attribution_service(
    kms: KmsEncryptionService = Depends(get_kms_service),
    sts: AwsStsService = Depends(get_sts_service),
    pricing: PricingService = Depends(get_pricing_service),
) -> CostAttributionService:
    return CostAttributionService(kms=kms, sts=sts, pricing=pricing)


def get_remediation_runner(
    kms: KmsEncryptionService = Depends(get_kms_service),
    sts: AwsStsService = Depends(get_sts_service),
    sqs: SqsQueueService = Depends(get_sqs_service),
    notifications: NotificationService = Depends(get_notification_service),
) -> RemediationRunnerService:
    return RemediationRunnerService(kms=kms, sts=sts, sqs=sqs, notifications=notifications)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    token: str | None = None
    via_cookie = False
    if credentials is not None and credentials.credentials:
        token = credentials.credentials
    else:
        cookie_tok = request.cookies.get(ACCESS_COOKIE_NAME)
        if cookie_tok:
            token = cookie_tok
            via_cookie = True

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if via_cookie:
        verify_csrf_token(request)

    try:
        payload = decode_token(token, expected_type="access")
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    cache_key = f"user_auth:{user_id}"
    cached_user = api_cache.get(cache_key)
    if cached_user is not None:
        return cached_user

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )
    db.expunge(user)
    api_cache.set(cache_key, user, ttl_seconds=45.0)
    return user


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action",
            )
        return current_user

    return role_checker
