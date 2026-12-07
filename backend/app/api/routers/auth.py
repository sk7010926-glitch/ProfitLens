"""Authentication, verification, password recovery, profile, and account deletion routes."""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import (
    get_app_settings,
    get_auth_service,
    get_blob_store_dep,
    get_client_ip,
    get_current_auth_context,
    get_current_user,
    get_db,
    get_optional_user,
)
from app.api.schemas.auth import (
    AuthUserResponse,
    ChangePasswordRequest,
    ChangePasswordResponse,
    DeleteAccountRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MeResponse,
    MessageResponse,
    QuotaSummaryOut,
    RegisterRequest,
    RegisterResponse,
    ResendVerificationRequest,
    ResetPasswordRequest,
    UpdateProfileRequest,
    UserOut,
    VerifyEmailRequest,
)
from app.core.config import Settings
from app.core.exceptions import BadRequestError
from app.db.models import AuthSession, User
from app.services.auth_service import (
    SESSION_COOKIE_NAME,
    AuthService,
    clear_session_cookie,
    set_session_cookie,
)
from app.services.blob_store import DatasetBlobStore

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: RegisterRequest,
    response: Response,
    client_ip: str = Depends(get_client_ip),
    cfg: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> RegisterResponse:
    """Register a new unverified user, issue 24h verification token, and start session."""
    user, raw_session_token, sent = auth_service.register_user(
        db,
        email=str(payload.email),
        full_name=payload.full_name,
        password=payload.password,
        client_ip=client_ip,
    )
    set_session_cookie(response, raw_session_token, cfg)
    return RegisterResponse(user=UserOut.model_validate(user), verification_sent=sent)


@router.post("/verify-email", response_model=MessageResponse)
def verify_email(
    payload: VerifyEmailRequest,
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    """Verify email ownership strictly via POST with a single-use 24h token."""
    auth_service.verify_email_token(db, raw_token=payload.token)
    return MessageResponse(message="Email verified successfully.")


@router.post("/resend-verification", response_model=MessageResponse)
def resend_verification(
    payload: ResendVerificationRequest,
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
    optional_user: User | None = Depends(get_optional_user),
) -> MessageResponse:
    """Re-send verification instructions subject to email & daily rate limits."""
    target_email = (
        str(payload.email)
        if payload.email is not None
        else (optional_user.email if optional_user is not None else "")
    )
    if not target_email:
        raise BadRequestError(
            code="BAD_REQUEST",
            message="Provide an email address or an active session.",
        )
    auth_service.resend_verification(db, email=target_email)
    return MessageResponse(
        message="If an unverified account exists for that email, a verification link has been sent."
    )


@router.post("/login", response_model=AuthUserResponse)
def login(
    payload: LoginRequest,
    response: Response,
    client_ip: str = Depends(get_client_ip),
    cfg: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthUserResponse:
    """Authenticate email + passphrase and set host-only HttpOnly session cookie."""
    user, raw_session_token = auth_service.login_user(
        db,
        email=str(payload.email),
        password=payload.password,
        client_ip=client_ip,
    )
    set_session_cookie(response, raw_session_token, cfg)
    return AuthUserResponse(user=UserOut.model_validate(user))


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    """Always return uniform 200 while issuing single-use 15m reset token if user exists."""
    auth_service.request_password_reset(db, email=str(payload.email))
    return MessageResponse(
        message="If an account exists for that email, a reset link has been sent."
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(
    payload: ResetPasswordRequest,
    response: Response,
    cfg: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    """Consume single-use 15m reset token, update Argon2id hash, and revoke all sessions."""
    auth_service.reset_password_with_token(
        db, raw_token=payload.token, new_password=payload.new_password
    )
    clear_session_cookie(response, cfg)
    return MessageResponse(message="Password reset complete. Please sign in.")


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request,
    response: Response,
    cfg: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    """Revoke active server-side session and expire host-only cookie."""
    auth_service.logout_session(db, raw_token=request.cookies.get(SESSION_COOKIE_NAME))
    clear_session_cookie(response, cfg)
    return MessageResponse(message="Signed out successfully.")


@router.get("/me", response_model=MeResponse)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> MeResponse:
    """Return authenticated user profile, verification flag, and quota summary."""
    quota = auth_service.get_user_quota_summary(db, user_id=current_user.id)
    return MeResponse(
        user=UserOut.model_validate(current_user),
        quota=QuotaSummaryOut(**quota),
    )


@router.patch("/profile", response_model=AuthUserResponse)
def update_profile(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthUserResponse:
    """Update authenticated user's display name."""
    updated = auth_service.update_profile(
        db, user=current_user, full_name=payload.full_name
    )
    return AuthUserResponse(user=UserOut.model_validate(updated))


@router.post("/change-password", response_model=ChangePasswordResponse)
def change_password(
    payload: ChangePasswordRequest,
    auth_ctx: tuple[AuthSession, User] = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> ChangePasswordResponse:
    """Verify current password, rotate Argon2id hash, and revoke other active sessions."""
    current_session, current_user = auth_ctx
    revoked_count = auth_service.change_password(
        db,
        user=current_user,
        current_session=current_session,
        current_password=payload.current_password,
        new_password=payload.new_password,
    )
    return ChangePasswordResponse(
        message="Password updated. Other active sessions were signed out.",
        revoked_other_sessions=revoked_count,
    )


@router.delete("/account", response_model=MessageResponse)
def delete_account(
    payload: DeleteAccountRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    cfg: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    blob_store: DatasetBlobStore = Depends(get_blob_store_dep),
    auth_service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    """Verify current password, cascade DB deletion, queue blob cleanup, and sign out."""
    auth_service.delete_account(
        db,
        user=current_user,
        current_password=payload.current_password,
        blob_store=blob_store,
    )
    clear_session_cookie(response, cfg)
    return MessageResponse(message="Account permanently deleted.")
