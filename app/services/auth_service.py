import hashlib
from fastapi import HTTPException,status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select
from datetime import timedelta,datetime,timezone
from app.models import User,RefreshToken,EmailVerificationToken,PasswordResetToken
from app.core.security import hash_password,verify_password
from app.core.config import settings
from app.core.token import (
    create_access_token,create_refresh_token,verify_refresh_token,
    create_email_verification_token,create_password_reset_token
)
from app.worker.tasks import send_email_task
from app.core.logger import get_logger,log_calls


logger = get_logger(__name__)


@log_calls
async def register_service(email: str,password: str,db: AsyncSession):

    result = await db.execute(
        select(User).where(User.email == email)
    )

    user_exist = result.scalar_one_or_none()

    if user_exist:
        logger.warning("Registration rejected: email already exists")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,detail="email already exists")

    create_user = User(
        email=email,
        hashed_password=hash_password(password)
    )

    try:
        db.add(create_user)
        await db.flush()

        token, token_hash = create_email_verification_token()

        verification_token = EmailVerificationToken(
            user_id=create_user.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24)
        )

        db.add(verification_token)
        await db.commit()
        await db.refresh(create_user)

    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,detail="email already exists")

    except Exception:
        await db.rollback()
        raise

    send_email_task.delay(
        email,
        "Verify your email",
        f"Your verification token: {token}"
    )

    logger.info("Registration completed and verification email queued user_id=%s", create_user.id)

    return create_user


@log_calls
async def authentication_user(email: str,password: str,db: AsyncSession):

    result = await db.execute(
        select(User).where(
            (User.email == email)
        ))

    user = result.scalar_one_or_none()

    if not user or not verify_password(password,user.hashed_password):
        logger.warning("Authentication failed: invalid credentials")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    if not user.is_email_verified:
        logger.warning("Authentication rejected: email not verified user_id=%s", user.id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="Email is not verified")

    if not user.is_active:
        logger.warning("Authentication rejected: inactive account user_id=%s", user.id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is inactive")

    logger.info("Authentication successful user_id=%s", user.id)

    return user


@log_calls
async def login_service(form_data: OAuth2PasswordRequestForm,db: AsyncSession):

    user = await authentication_user(form_data.username,form_data.password,db)
    
    token = create_access_token(user.id,timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    refresh_token,jti,token_family,expires_at = create_refresh_token(user.id,timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS))

    db_refresh_token = RefreshToken(
            user_id=user.id,
            jti=jti,
            token_family=token_family,
            expires_at=expires_at)
    try:
        db.add(db_refresh_token)
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    
    logger.info("Login completed and refresh token stored user_id=%s", user.id)

    return {
        "access_token": token,
        "token_type": "bearer",
        "refresh_token": refresh_token}


@log_calls
async def refresh_service(refresh_token: str,db: AsyncSession):

    user_id,jti,token_family,expires_at = verify_refresh_token(refresh_token)

    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.jti == jti
        ).with_for_update()
    )

    db_refresh_token = result.scalar_one_or_none()

    if not db_refresh_token:
        logger.warning("Refresh rejected: token record not found user_id=%s", user_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,detail="Invalid refresh token")

    if (
        db_refresh_token.revoked_at is not None
        or db_refresh_token.expires_at <= datetime.now(timezone.utc)
        or db_refresh_token.user_id != user_id
        or db_refresh_token.token_family != token_family
    ):
        logger.warning("Refresh rejected: token invalid or revoked user_id=%s", user_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,detail="Refresh token is invalid or revoked")

    result = await db.execute(
        select(User).where(User.id == user_id)
    )

    user = result.scalar_one_or_none()

    if not user:
        logger.warning("Refresh rejected: user not found user_id=%s", user_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,detail="User not found")

    if not user.is_active or not user.is_email_verified:
        logger.warning("Refresh rejected: inactive or unverified account user_id=%s", user.id)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,detail="Account is inactive or email is not verified")

    db_refresh_token.revoked_at = datetime.now(timezone.utc)

    new_access_token = create_access_token(
        user.id,
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    new_refresh_token, new_jti, new_token_family, new_expires_at = create_refresh_token(
        user.id,
        timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        token_family=token_family
    )

    new_db_refresh_token = RefreshToken(
        user_id=user.id,
        jti=new_jti,
        token_family=new_token_family,
        expires_at=new_expires_at
    )

    db.add(new_db_refresh_token)

    try:
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    logger.info("Refresh token rotated successfully user_id=%s", user.id)

    return {
        "access_token": new_access_token,
        "token_type": "bearer",
        "refresh_token": new_refresh_token
    }


@log_calls
async def logout_service(refresh_token: str,db: AsyncSession):

    user_id,jti,token_family,expires_at = verify_refresh_token(refresh_token)

    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.jti == jti,
            RefreshToken.user_id == user_id
        ).with_for_update()
    )

    db_refresh_token = result.scalar_one_or_none()

    if not db_refresh_token:
        logger.warning("Logout rejected: refresh token not found user_id=%s", user_id)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail="Invalid refresh token")

    if db_refresh_token.revoked_at is not None:
        logger.warning("Logout rejected: token already revoked user_id=%s", user_id)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail="Refresh token has already been revoked")

    db_refresh_token.revoked_at = datetime.now(timezone.utc)

    try:
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    logger.info("Logout completed successfully user_id=%s", user_id)

    return {"message": "Logged out successfully"}


@log_calls
async def verify_email_service(token: str,db: AsyncSession):

    token_hash = hashlib.sha256(token.encode()).hexdigest()

    result = await db.execute(
        select(EmailVerificationToken).where(
            EmailVerificationToken.token_hash == token_hash
        ).with_for_update()
    )

    db_token = result.scalar_one_or_none()

    if not db_token or db_token.used_at is not None or db_token.expires_at <= datetime.now(timezone.utc):
        logger.warning("Email verification rejected: invalid, used or expired token")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,detail="Invalid or expired verification token")

    result = await db.execute(
        select(User).where(
            User.id == db_token.user_id
        )
    )

    user = result.scalar_one_or_none()

    if not user:
        logger.warning("Email verification rejected: associated user not found")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,detail="Invalid or expired verification token")

    user.is_email_verified = True
    db_token.used_at = datetime.now(timezone.utc)

    try:
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    logger.info("Email verified successfully user_id=%s", user.id)

    return {"message": "Email verified successfully"}


@log_calls
async def resend_verification_service(email: str,db: AsyncSession):

    result = await db.execute(
        select(User).where(
            User.email == email
        )
    )

    user = result.scalar_one_or_none()

    if user and not user.is_email_verified:

        try:
            now = datetime.now(timezone.utc)

            result = await db.execute(
                select(EmailVerificationToken).where(
                    EmailVerificationToken.user_id == user.id,
                    EmailVerificationToken.used_at.is_(None)
                ))

            old_tokens = result.scalars().all()

            for old_token in old_tokens:
                old_token.used_at = now

            token,token_hash = create_email_verification_token()

            verification_token = EmailVerificationToken(
                user_id=user.id,
                token_hash=token_hash,
                expires_at=now + timedelta(hours=24))

            db.add(verification_token)
            await db.commit()

        except Exception:
            await db.rollback()
            raise

        send_email_task.delay(
            email,
            "Verify your email",
            f"Your verification token: {token}")

        logger.info("Verification email resent user_id=%s", user.id)

    return {"message": "If the account requires verification, a verification email has been sent."}


@log_calls
async def forgot_password_service(email: str,db: AsyncSession):

    result = await db.execute(
        select(User).where(
            User.email == email
        )
    )

    user = result.scalar_one_or_none()

    if user and user.is_active and user.is_email_verified:

        try:
            now = datetime.now(timezone.utc)

            result = await db.execute(
                select(PasswordResetToken).where(
                    PasswordResetToken.user_id == user.id,
                    PasswordResetToken.used_at.is_(None)
                ))

            old_tokens = result.scalars().all()

            for old_token in old_tokens:
                old_token.used_at = now

            token,token_hash = create_password_reset_token()

            reset_token = PasswordResetToken(
                user_id=user.id,
                token_hash=token_hash,
                expires_at=now + timedelta(hours=1))

            db.add(reset_token)
            await db.commit()

        except Exception:
            await db.rollback()
            raise

        send_email_task.delay(
            email,
            "Reset your password",
            f"Your password reset token: {token}"
        )

        logger.info("Password reset email queued user_id=%s", user.id)

    return {"message": "If the account exists, a password reset email has been sent."}


@log_calls
async def reset_password_service(token: str,new_password: str,db: AsyncSession):

    token_hash = hashlib.sha256(token.encode()).hexdigest()

    result = await db.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == token_hash
        ).with_for_update()
    )

    reset_token = result.scalar_one_or_none()

    if not reset_token or reset_token.used_at is not None or reset_token.expires_at <= datetime.now(timezone.utc):
        logger.warning("Password reset rejected: invalid, used or expired token")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Invalid or expired reset token")

    result = await db.execute(
        select(User).where(
            User.id == reset_token.user_id
        )
    )

    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        logger.warning("Password reset rejected: user not found or inactive")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Invalid reset token")

    try:
        now = datetime.now(timezone.utc)

        user.hashed_password = hash_password(new_password)
        reset_token.used_at = now

        result = await db.execute(
            select(RefreshToken).where(
                RefreshToken.user_id == user.id,
                RefreshToken.revoked_at.is_(None)
            )
        )

        refresh_tokens = result.scalars().all()

        for refresh_token in refresh_tokens:
            refresh_token.revoked_at = now

        await db.commit()

        logger.info(
            "Password reset completed user_id=%s revoked_refresh_tokens=%s",
            user.id,
            len(refresh_tokens),
        )

    except Exception:
        await db.rollback()
        raise

    return {"message": "Password reset successfully"}
