"""
app/api/v1/endpoints/auth.py
Authentication endpoints: register, login, refresh, logout,
email verification, and password reset.
"""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import (
    get_current_user,
    get_db,
    rate_limiter,
)
from app.core.logging import get_logger
from app.core.security import create_access_token, create_refresh_token
from app.models.token import EmailTokenType
from app.models.user import User
from app.schemas.user import (
    LoginRequest,
    MessageResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    RefreshRequest,
    RegisterRequest,
    ResendVerificationRequest,
    TokenResponse,
    UserResponse,
)
from app.services.email_service import EmailService
from app.services.token_service import TokenService
from app.services.user_service import UserService

router = APIRouter(prefix="/auth", tags=["auth"])
logger = get_logger(__name__)

_auth_limiter = Depends(rate_limiter(limit=settings.AUTH_RATE_LIMIT_PER_MINUTE))


@router.post(
    "/register",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_auth_limiter],
)
async def register(
    body: RegisterRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    svc = UserService(db)
    if await svc.get_by_email(body.email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )
    user = await svc.create(body)
    token_svc = TokenService(db)
    token = await token_svc.create_email_token(user.id, EmailTokenType.VERIFICATION)

    email_svc = EmailService()
    background_tasks.add_task(email_svc.send_verification_email, user.email, token)

    logger.info("User registered", extra={"user_id": str(user.id)})
    return {"message": "Registration successful. Please check your email to verify your account."}


@router.post("/login", response_model=TokenResponse, dependencies=[_auth_limiter])
async def login(
    body: LoginRequest,
    db: AsyncSession = Depends(get_db),
):
    svc = UserService(db)
    user = await svc.authenticate(body.email, body.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled",
        )

    token_svc = TokenService(db)
    refresh_raw = await token_svc.create_refresh_token(user.id)
    await svc.update_last_login(user)

    logger.info("User logged in", extra={"user_id": str(user.id)})
    return {
        "access_token": create_access_token(str(user.id), user.role.value),
        "refresh_token": refresh_raw,
    }


@router.post("/refresh", response_model=TokenResponse)
async def refresh_tokens(
    body: RefreshRequest,
    db: AsyncSession = Depends(get_db),
):
    token_svc = TokenService(db)
    record = await token_svc.get_valid_refresh_token(body.refresh_token)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    # Rotate: revoke old, issue new pair
    await token_svc.revoke_refresh_token(body.refresh_token)
    new_refresh = await token_svc.create_refresh_token(record.user_id)

    user_svc = UserService(db)
    user = await user_svc.get_by_id(record.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    return {
        "access_token": create_access_token(str(user.id), user.role.value),
        "refresh_token": new_refresh,
    }


@router.post("/logout", response_model=MessageResponse)
async def logout(
    body: RefreshRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    token_svc = TokenService(db)
    await token_svc.revoke_refresh_token(body.refresh_token)
    logger.info("User logged out", extra={"user_id": str(current_user.id)})
    return {"message": "Logged out successfully"}


@router.get("/verify-email", response_model=MessageResponse)
async def verify_email(
    token: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    token_svc = TokenService(db)
    record = await token_svc.get_valid_email_token(token, EmailTokenType.VERIFICATION)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification token",
        )

    user_svc = UserService(db)
    user = await user_svc.get_by_id(record.user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    await user_svc.verify_email(user)
    await token_svc.consume_email_token(record)
    logger.info("Email verified", extra={"user_id": str(user.id)})
    return {"message": "Email verified successfully"}


@router.post("/resend-verification", response_model=MessageResponse, dependencies=[_auth_limiter])
async def resend_verification(
    body: ResendVerificationRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    svc = UserService(db)
    user = await svc.get_by_email(body.email)
    # Always return 200 to prevent email enumeration
    if user and not user.is_email_verified:
        token_svc = TokenService(db)
        token = await token_svc.create_email_token(user.id, EmailTokenType.VERIFICATION)
        email_svc = EmailService()
        background_tasks.add_task(email_svc.send_verification_email, user.email, token)
    return {"message": "If that email exists and is unverified, a new link has been sent."}


@router.post("/forgot-password", response_model=MessageResponse, dependencies=[_auth_limiter])
async def forgot_password(
    body: PasswordResetRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    svc = UserService(db)
    user = await svc.get_by_email(body.email)
    if user and user.is_active:
        token_svc = TokenService(db)
        token = await token_svc.create_email_token(
            user.id, EmailTokenType.PASSWORD_RESET, ttl_hours=1
        )
        email_svc = EmailService()
        background_tasks.add_task(email_svc.send_password_reset_email, user.email, token)
    return {"message": "If that account exists, a password reset link has been sent."}


@router.post("/reset-password", response_model=MessageResponse, dependencies=[_auth_limiter])
async def reset_password(
    body: PasswordResetConfirm,
    db: AsyncSession = Depends(get_db),
):
    token_svc = TokenService(db)
    record = await token_svc.get_valid_email_token(body.token, EmailTokenType.PASSWORD_RESET)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset token",
        )

    user_svc = UserService(db)
    user = await user_svc.get_by_id(record.user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    await user_svc.update_password(user, body.new_password)
    await token_svc.consume_email_token(record)
    # Invalidate all sessions after password change
    await token_svc.revoke_all_user_tokens(user.id)
    logger.info("Password reset", extra={"user_id": str(user.id)})
    return {"message": "Password reset successfully. Please log in with your new password."}
