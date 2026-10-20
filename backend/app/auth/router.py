import uuid

from fastapi import APIRouter, Cookie, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import service, two_factor
from app.auth.dependencies import CurrentUser, get_current_user
from app.auth.models import AuthSession
from app.auth.schemas import (
    ChangePasswordRequest,
    EmailRequest,
    LoginRequest,
    MessageResponse,
    RecoveryCodesOut,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SessionOut,
    TokenRequest,
    TokenResponse,
    TwoFactorCodeRequest,
    TwoFactorDisableRequest,
    TwoFactorLoginRequest,
    TwoFactorRequiredResponse,
    TwoFactorSetupOut,
    TwoFactorStatusOut,
)
from app.core.client_info import get_client_info
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AuthenticationError, NotFoundError
from app.core.rate_limit import enforce_rate_limit
from app.core.security import hash_token
from app.users.schemas import UserOut

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE_PATH = "/api/v1/auth"
GENERIC_EMAIL_MESSAGE = "If an account exists for this email, we have sent instructions."


async def _limit_by_ip(request: Request, bucket: str) -> None:
    client = get_client_info(request)
    await enforce_rate_limit(
        bucket, client.ip or "unknown", get_settings().rate_limit_login_per_minute, 60
    )


def _set_refresh_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        settings.refresh_cookie_name,
        token,
        max_age=settings.refresh_token_ttl_days * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path=REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        settings.refresh_cookie_name,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


def _token_response(response: Response, tokens: service.IssuedTokens) -> TokenResponse:
    _set_refresh_cookie(response, tokens.refresh_token)
    return TokenResponse(
        access_token=tokens.access_token,
        expires_at=tokens.access_expires_at,
        user=UserOut.model_validate(tokens.user),
        idle_timeout_seconds=get_settings().session_idle_timeout_minutes * 60,
    )


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest, request: Request, db: AsyncSession = Depends(get_db)
) -> UserOut:
    await _limit_by_ip(request, "register")
    user = await service.register_user(
        db,
        email=body.email,
        full_name=body.full_name,
        password=body.password,
        client=get_client_info(request),
    )
    return UserOut.model_validate(user)


@router.post("/login", response_model=TokenResponse | TwoFactorRequiredResponse)
async def login(
    body: LoginRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)
) -> TokenResponse | TwoFactorRequiredResponse:
    await _limit_by_ip(request, "login")
    result = await service.authenticate(
        db, email=body.email, password=body.password, client=get_client_info(request)
    )
    if isinstance(result, service.TwoFactorChallenge):
        return TwoFactorRequiredResponse(challenge=result.token)
    return _token_response(response, result)


@router.post("/login/2fa", response_model=TokenResponse)
async def login_two_factor(
    body: TwoFactorLoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    await _limit_by_ip(request, "login_2fa")
    # Also per account, so codes can't be guessed from many addresses.
    user_id = two_factor.read_challenge(body.challenge)
    await enforce_rate_limit("login_2fa_user", str(user_id), 5, 60)
    tokens = await service.complete_two_factor_login(
        db, challenge=body.challenge, code=body.code, client=get_client_info(request)
    )
    return _token_response(response, tokens)


@router.get("/2fa", response_model=TwoFactorStatusOut)
async def two_factor_status(
    current: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> TwoFactorStatusOut:
    return TwoFactorStatusOut(
        enabled=current.user.two_factor_enabled,
        recovery_codes_left=await two_factor.remaining_recovery_codes(db, current.user),
    )


@router.post("/2fa/setup", response_model=TwoFactorSetupOut)
async def two_factor_setup(
    current: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> TwoFactorSetupOut:
    secret, uri = await two_factor.start_setup(db, current.user)
    return TwoFactorSetupOut(secret=secret, otpauth_uri=uri)


@router.post("/2fa/enable", response_model=RecoveryCodesOut)
async def two_factor_enable(
    body: TwoFactorCodeRequest,
    request: Request,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RecoveryCodesOut:
    await enforce_rate_limit("2fa_manage", str(current.user.id), 10, 60)
    codes = await two_factor.enable(db, current.user, body.code, client=get_client_info(request))
    return RecoveryCodesOut(codes=codes)


@router.post("/2fa/disable", status_code=status.HTTP_204_NO_CONTENT)
async def two_factor_disable(
    body: TwoFactorDisableRequest,
    request: Request,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await enforce_rate_limit("2fa_manage", str(current.user.id), 10, 60)
    await two_factor.disable(
        db, current.user, password=body.password, code=body.code, client=get_client_info(request)
    )


@router.post("/2fa/recovery-codes", response_model=RecoveryCodesOut)
async def two_factor_recovery_codes(
    body: TwoFactorCodeRequest,
    request: Request,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RecoveryCodesOut:
    await enforce_rate_limit("2fa_manage", str(current.user.id), 10, 60)
    codes = await two_factor.regenerate_recovery_codes(
        db, current.user, body.code, client=get_client_info(request)
    )
    return RecoveryCodesOut(codes=codes)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    refresh_cookie: str | None = Cookie(default=None, alias=get_settings().refresh_cookie_name),
    body: RefreshRequest | None = None,
) -> TokenResponse:
    if not refresh_cookie:
        raise AuthenticationError("Session expired. Please sign in again.", code="SESSION_EXPIRED")
    try:
        tokens = await service.refresh_session(
            db,
            refresh_token=refresh_cookie,
            client=get_client_info(request),
            idle_seconds=body.idle_seconds if body else None,
        )
    except AuthenticationError as exc:
        # Clear the stale cookie on the error response too.
        settings = get_settings()
        exc.headers = {
            "set-cookie": f"{settings.refresh_cookie_name}=; Max-Age=0; "
            f"Path={REFRESH_COOKIE_PATH}; "
            "HttpOnly; SameSite=strict" + ("; Secure" if settings.cookie_secure else "")
        }
        raise
    return _token_response(response, tokens)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    refresh_cookie: str | None = Cookie(default=None, alias=get_settings().refresh_cookie_name),
) -> None:
    # Works with only the refresh cookie so users can sign out after the access token expired.
    if refresh_cookie:
        session = await db.scalar(
            select(AuthSession).where(AuthSession.refresh_token_hash == hash_token(refresh_cookie))
        )
        if session is not None:
            await service.revoke_session(
                db, session, client=get_client_info(request), action="auth.logout"
            )
    _clear_refresh_cookie(response)


@router.get("/me", response_model=UserOut)
async def me(current: CurrentUser = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(current.user)


@router.get("/sessions", response_model=list[SessionOut])
async def list_sessions(
    current: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> list[SessionOut]:
    sessions = await service.list_active_sessions(db, current.user.id)
    return [
        SessionOut(
            id=str(s.id),
            created_at=s.created_at,
            last_used_at=s.last_used_at,
            expires_at=s.expires_at,
            ip_address=str(s.ip_address) if s.ip_address else None,
            user_agent=s.user_agent,
            current=s.id == current.session.id,
        )
        for s in sessions
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_session(
    session_id: uuid.UUID,
    request: Request,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    session = await db.get(AuthSession, session_id)
    if session is None or session.user_id != current.user.id:
        raise NotFoundError()
    await service.revoke_session(
        db, session, client=get_client_info(request), action="auth.session_revoked"
    )


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(
    body: TokenRequest, request: Request, db: AsyncSession = Depends(get_db)
) -> MessageResponse:
    await _limit_by_ip(request, "email_token")
    await service.verify_email(db, body.token, client=get_client_info(request))
    return MessageResponse(message="Your email address has been verified.")


@router.post(
    "/resend-verification", response_model=MessageResponse, status_code=status.HTTP_202_ACCEPTED
)
async def resend_verification(
    body: EmailRequest, request: Request, db: AsyncSession = Depends(get_db)
) -> MessageResponse:
    await _limit_by_ip(request, "email_send")
    await service.resend_verification(db, body.email)
    return MessageResponse(message=GENERIC_EMAIL_MESSAGE)


@router.post(
    "/forgot-password", response_model=MessageResponse, status_code=status.HTTP_202_ACCEPTED
)
async def forgot_password(
    body: EmailRequest, request: Request, db: AsyncSession = Depends(get_db)
) -> MessageResponse:
    await _limit_by_ip(request, "email_send")
    await service.request_password_reset(db, body.email, client=get_client_info(request))
    return MessageResponse(message=GENERIC_EMAIL_MESSAGE)


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(
    body: ResetPasswordRequest, request: Request, db: AsyncSession = Depends(get_db)
) -> MessageResponse:
    await _limit_by_ip(request, "email_token")
    await service.reset_password(db, body.token, body.password, client=get_client_info(request))
    return MessageResponse(message="Your password has been reset. Please sign in.")


@router.post("/change-password", response_model=MessageResponse)
async def change_password(
    body: ChangePasswordRequest,
    request: Request,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    await service.change_password(
        db,
        current.user,
        current.session.id,
        body.current_password,
        body.new_password,
        client=get_client_info(request),
    )
    return MessageResponse(
        message="Your password has been changed. Other sessions were signed out."
    )
