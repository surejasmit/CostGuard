import secrets
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Body,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.deps import (
    ACCESS_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    get_current_user,
    verify_csrf_token,
)
from app.core.config import get_settings
from app.core.middleware import limiter
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    needs_password_rehash,
    verify_password,
)
from app.db.session import get_db
from app.models.auth_token import AuthActionToken, AuthTokenPurpose
from app.models.organization import Organization
from app.models.refresh_token import RefreshToken
from app.models.user import User, UserRole
from app.schemas.auth import (
    AuthConfigResponse,
    ForgotPasswordRequest,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    TokenResponse,
    UpdatePreferencesRequest,
    UserResponse,
    VerifyEmailRequest,
)
from app.services.audit import record_audit_event
from app.services.auth_emails import (
    dispatch_auth_email,
    get_dev_outbox,
    render_login_alert_email,
    render_password_reset_email,
    render_welcome_verify_email,
)
from app.services.cache import api_cache

router = APIRouter(prefix="/auth", tags=["auth"])


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _issue_tokens_for_user(db: Session, user: User, family_id: str | None = None) -> TokenResponse:
    settings = get_settings()
    access_token = create_access_token(
        subject=str(user.id),
        org_id=str(user.org_id),
        role=user.role.value,
    )
    refresh_token, jti, fam, expires_at = create_refresh_token(
        subject=str(user.id),
        org_id=str(user.org_id),
        family_id=family_id,
    )
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            jti=jti,
            family_id=fam,
            expires_at=expires_at,
        )
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


def _set_auth_cookies(
    response: Response, tokens: TokenResponse, *, remember_me: bool = False
) -> None:
    settings = get_settings()
    refresh_max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400 if remember_me else None
    csrf_token = secrets.token_urlsafe(24)

    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=tokens.access_token,
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
        secure=settings.COOKIE_SECURE,
        max_age=tokens.expires_in,
        path="/",
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=tokens.refresh_token,
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
        secure=settings.COOKIE_SECURE,
        max_age=refresh_max_age,
        path="/api/v1/auth",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        samesite=settings.COOKIE_SAMESITE,
        secure=settings.COOKIE_SECURE,
        max_age=refresh_max_age,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=ACCESS_COOKIE_NAME,
        path="/",
        samesite=settings.COOKIE_SAMESITE,
        secure=settings.COOKIE_SECURE,
    )
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path="/api/v1/auth",
        samesite=settings.COOKIE_SAMESITE,
        secure=settings.COOKIE_SECURE,
    )
    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        path="/",
        samesite=settings.COOKIE_SAMESITE,
        secure=settings.COOKIE_SECURE,
    )


def _create_action_token(
    db: Session,
    *,
    user: User,
    purpose: AuthTokenPurpose,
) -> str:
    settings = get_settings()
    raw_token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    db.execute(
        update(AuthActionToken)
        .where(
            AuthActionToken.user_id == user.id,
            AuthActionToken.purpose == purpose,
            AuthActionToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    db.add(
        AuthActionToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_token(raw_token),
            expires_at=now + timedelta(minutes=settings.AUTH_ACTION_TOKEN_TTL_MINUTES),
        )
    )
    return raw_token


@router.get("/config", response_model=AuthConfigResponse)
def get_auth_config() -> AuthConfigResponse:
    settings = get_settings()
    return AuthConfigResponse(
        oauth_enabled=settings.OAUTH_ENABLED,
        totp_enabled=settings.TOTP_ENABLED,
        environment=settings.ENVIRONMENT,
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
def register(
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    payload: RegisterRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    settings = get_settings()
    normalized_email = payload.email.lower().strip()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    org = Organization(name=payload.organization_name.strip())
    db.add(org)
    db.flush()

    user = User(
        org_id=org.id,
        email=normalized_email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=UserRole.OWNER,
        is_active=True,
        email_verified=False,
    )
    db.add(user)
    db.flush()

    raw_verify_token = _create_action_token(db, user=user, purpose=AuthTokenPurpose.VERIFY_EMAIL)
    tokens = _issue_tokens_for_user(db, user) if payload.auto_login else None
    record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=user.id,
        action="auth.register",
        target_type="organization",
        target_id=str(org.id),
        details={"email": normalized_email},
    )
    db.commit()
    if db.expire_on_commit:
        db.refresh(user)
    verify_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/verify-email?token={raw_verify_token}"
    user_id = user.id
    user_email = user.email
    user_full_name = user.full_name
    org_name = org.name
    db.expunge(user)
    api_cache.set(f"user_auth:{user_id}", user, ttl_seconds=45.0)
    subj, text_body, html_body = render_welcome_verify_email(
        full_name=user_full_name,
        verify_url=verify_url,
        email=user_email,
        organization_name=org_name,
    )
    dispatch_auth_email(
        to_email=user_email,
        subject=subj,
        text_body=text_body,
        html_body=html_body,
        action_url=verify_url,
        background_tasks=background_tasks,
    )
    if tokens is None:
        _clear_auth_cookies(response)
        return TokenResponse(access_token="", refresh_token="", expires_in=0)
    _set_auth_cookies(response, tokens, remember_me=True)
    return tokens


@router.post("/login", response_model=TokenResponse)
@limiter.limit("20/minute")
def login(
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    settings = get_settings()
    now = datetime.now(UTC)
    normalized_email = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == normalized_email))

    if user and user.locked_until is not None and _ensure_utc(user.locked_until) > now:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Too many failed sign-in attempts. Wait {settings.LOGIN_LOCKOUT_MINUTES} "
                "minutes or reset your password."
            ),
        )

    if not user or not verify_password(payload.password, user.hashed_password):
        if user:
            user.failed_login_attempts = int(user.failed_login_attempts or 0) + 1
            if user.failed_login_attempts >= settings.LOGIN_LOCKOUT_THRESHOLD:
                user.locked_until = now + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
                record_audit_event(
                    db,
                    org_id=user.org_id,
                    actor_user_id=user.id,
                    action="auth.account_locked",
                    target_type="user",
                    target_id=str(user.id),
                    status="failed",
                    details={"attempts": user.failed_login_attempts},
                )
                db.commit()
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=(
                        f"Too many failed sign-in attempts. Wait {settings.LOGIN_LOCKOUT_MINUTES} "
                        "minutes or reset your password."
                    ),
                )
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        )

    user.failed_login_attempts = 0
    user.locked_until = None
    if needs_password_rehash(user.hashed_password):
        user.hashed_password = hash_password(payload.password)
    tokens = _issue_tokens_for_user(db, user)
    record_audit_event(
        db,
        org_id=user.org_id,
        actor_user_id=user.id,
        action="auth.login",
        target_type="user",
        target_id=str(user.id),
    )
    db.commit()
    if db.expire_on_commit:
        db.refresh(user)
    user_id = user.id
    user_email = user.email
    user_full_name = user.full_name
    db.expunge(user)
    api_cache.set(f"user_auth:{user_id}", user, ttl_seconds=45.0)

    forwarded_for = request.headers.get("x-forwarded-for", "")
    client_ip = (
        forwarded_for.split(",")[0].strip()
        if forwarded_for
        else (request.client.host if request.client else None)
    )
    base_url = settings.FRONTEND_BASE_URL.rstrip("/")
    subj, text_body, html_body = render_login_alert_email(
        full_name=user_full_name,
        email=user_email,
        signed_in_at=now,
        ip_address=client_ip,
        user_agent=request.headers.get("user-agent"),
        dashboard_url=f"{base_url}/dashboard",
        reset_url=f"{base_url}/forgot-password",
    )
    dispatch_auth_email(
        to_email=user_email,
        subject=subj,
        text_body=text_body,
        html_body=html_body,
        action_url=f"{base_url}/dashboard",
        background_tasks=background_tasks,
    )

    _set_auth_cookies(response, tokens, remember_me=payload.remember_me)
    return tokens


@router.post("/refresh", response_model=TokenResponse)
@limiter.limit("30/minute")
def refresh(
    request: Request,
    response: Response,
    payload: RefreshRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> TokenResponse:
    raw_refresh = payload.refresh_token if payload and payload.refresh_token else None
    used_cookie = False
    if not raw_refresh:
        raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
        if raw_refresh:
            used_cookie = True

    if not raw_refresh:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token was not provided",
        )
    if used_cookie:
        verify_csrf_token(request)

    try:
        claims = decode_token(raw_refresh, expected_type="refresh")
    except jwt.PyJWTError as exc:
        _clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        ) from exc

    token_record = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_refresh))
    )
    if not token_record:
        _clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token not recognized",
        )

    now = datetime.now(UTC)
    if token_record.revoked_at is not None:
        # Refresh token reuse detected: revoke entire token family.
        db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.family_id == token_record.family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked",
        )

    expires_at = _ensure_utc(token_record.expires_at)
    if expires_at <= now:
        _clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token expired",
        )

    user = db.get(User, token_record.user_id)
    if not user or not user.is_active:
        _clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )

    token_record.revoked_at = now
    tokens = _issue_tokens_for_user(db, user, family_id=claims.get("family_id"))
    db.commit()
    _set_auth_cookies(response, tokens, remember_me=True)
    return tokens


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    payload: RefreshRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    raw_refresh = (
        payload.refresh_token if payload and payload.refresh_token else None
    ) or request.cookies.get(REFRESH_COOKIE_NAME)

    if raw_refresh:
        token_record = db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == hash_token(raw_refresh),
                RefreshToken.user_id == current_user.id,
            )
        )
        if token_record and token_record.revoked_at is None:
            token_record.revoked_at = datetime.now(UTC)

    record_audit_event(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        action="auth.logout",
        target_type="user",
        target_id=str(current_user.id),
    )
    db.commit()
    api_cache.delete(f"user_auth:{current_user.id}")
    _clear_auth_cookies(response)


@router.post("/verify-email")
@limiter.limit("30/minute")
def verify_email(
    request: Request,
    payload: VerifyEmailRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    now = datetime.now(UTC)
    rec = db.scalar(
        select(AuthActionToken).where(
            AuthActionToken.token_hash == hash_token(payload.token),
            AuthActionToken.purpose == AuthTokenPurpose.VERIFY_EMAIL,
        )
    )
    if not rec or _ensure_utc(rec.expires_at) <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification link is invalid or has expired. Request a new email.",
        )

    user = db.get(User, rec.user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account could not be verified.",
        )

    if rec.used_at is not None:
        if user.email_verified:
            return {"status": "verified"}
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification link is invalid or has expired. Request a new email.",
        )

    rec.used_at = now
    user.email_verified = True
    record_audit_event(
        db,
        org_id=user.org_id,
        actor_user_id=user.id,
        action="auth.email_verified",
        target_type="user",
        target_id=str(user.id),
    )
    db.commit()
    api_cache.delete(f"user_auth:{user.id}")
    return {"status": "verified"}


@router.post("/resend-verification")
@limiter.limit("10/minute")
def resend_verification(
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    user = db.get(User, current_user.id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.email_verified:
        return {"status": "already_verified"}

    settings = get_settings()
    raw_token = _create_action_token(db, user=user, purpose=AuthTokenPurpose.VERIFY_EMAIL)
    db.commit()
    verify_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/verify-email?token={raw_token}"
    subj, text_body, html_body = render_welcome_verify_email(
        full_name=user.full_name, verify_url=verify_url
    )
    dispatch_auth_email(
        to_email=user.email,
        subject=subj,
        text_body=text_body,
        html_body=html_body,
        action_url=verify_url,
        background_tasks=background_tasks,
    )
    return {"status": "sent"}


@router.post("/resend-verification-email")
@limiter.limit("10/minute")
def resend_verification_by_email(
    request: Request,
    background_tasks: BackgroundTasks,
    payload: ResendVerificationRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    settings = get_settings()
    normalized = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == normalized))
    if user and user.is_active and not user.email_verified:
        raw_token = _create_action_token(db, user=user, purpose=AuthTokenPurpose.VERIFY_EMAIL)
        db.commit()
        verify_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/verify-email?token={raw_token}"
        subj, text_body, html_body = render_welcome_verify_email(
            full_name=user.full_name, verify_url=verify_url
        )
        dispatch_auth_email(
            to_email=user.email,
            subject=subj,
            text_body=text_body,
            html_body=html_body,
            action_url=verify_url,
            background_tasks=background_tasks,
        )
    return {"status": "sent"}


@router.post("/forgot-password")
@limiter.limit("10/minute")
def forgot_password(
    request: Request,
    background_tasks: BackgroundTasks,
    payload: ForgotPasswordRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    settings = get_settings()
    normalized = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == normalized))
    if user and user.is_active:
        raw_reset = _create_action_token(db, user=user, purpose=AuthTokenPurpose.PASSWORD_RESET)
        record_audit_event(
            db,
            org_id=user.org_id,
            actor_user_id=user.id,
            action="auth.password_reset_requested",
            target_type="user",
            target_id=str(user.id),
        )
        db.commit()
        reset_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/reset-password?token={raw_reset}"
        subj, text_body, html_body = render_password_reset_email(
            full_name=user.full_name, reset_url=reset_url
        )
        dispatch_auth_email(
            to_email=user.email,
            subject=subj,
            text_body=text_body,
            html_body=html_body,
            action_url=reset_url,
            background_tasks=background_tasks,
        )
    # Non-enumerating response regardless of whether email exists
    return {
        "message": "If an account exists for that email, reset instructions have been sent.",
    }


@router.post("/reset-password")
@limiter.limit("15/minute")
def reset_password(
    request: Request,
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    now = datetime.now(UTC)
    rec = db.scalar(
        select(AuthActionToken).where(
            AuthActionToken.token_hash == hash_token(payload.token),
            AuthActionToken.purpose == AuthTokenPurpose.PASSWORD_RESET,
        )
    )
    if not rec or rec.used_at is not None or _ensure_utc(rec.expires_at) <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset link is invalid or has expired. Request a new password reset.",
        )

    user = db.get(User, rec.user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to reset password for this account.",
        )

    rec.used_at = now
    user.hashed_password = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None

    # Revoke all active refresh tokens upon password change
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    record_audit_event(
        db,
        org_id=user.org_id,
        actor_user_id=user.id,
        action="auth.password_reset",
        target_type="user",
        target_id=str(user.id),
    )
    db.commit()
    api_cache.delete(f"user_auth:{user.id}")
    return {"status": "password_reset"}


@router.patch("/preferences", response_model=UserResponse)
def update_preferences(
    payload: UpdatePreferencesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    user = db.get(User, current_user.id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    user.theme_preference = payload.theme_preference
    db.commit()
    db.refresh(user)
    api_cache.delete(f"user_auth:{user.id}")
    return user


@router.get("/dev-outbox")
def dev_outbox(email: str | None = Query(default=None)) -> list[dict]:
    """Non-production transactional email inspector (disabled in prod)."""
    settings = get_settings()
    if settings.ENVIRONMENT == "prod":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    return get_dev_outbox(email=email)


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)) -> User:
    return current_user
