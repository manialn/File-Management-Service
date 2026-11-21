import pytest
from unittest.mock import patch
from fastapi import status
from datetime import datetime,timedelta,timezone
from app.models import EmailVerificationToken,PasswordResetToken
from app.core.token import create_email_verification_token,create_password_reset_token
from app.core.security import verify_password


@pytest.mark.asyncio
@patch("app.services.auth_service.send_email_task.delay")
async def test_register_success(mock_email,client):
    response = await client.post(
        "/auth/register",
        json={
            "email": "register@example.com",
            "password": "StrongPassword123"
        }
    )
    
    assert response.status_code == status.HTTP_201_CREATED
    mock_email.assert_called_once()


@pytest.mark.asyncio
@patch("app.services.auth_service.send_email_task.delay")
async def test_register_duplicate_email(mock_email,client):
    payload = {
        "email": "duplicate@example.com",
        "password": "StrongPassword123"
    }

    first_response = await client.post("/auth/register", json=payload)
    second_response = await client.post("/auth/register", json=payload)

    assert first_response.status_code == status.HTTP_201_CREATED
    assert second_response.status_code == status.HTTP_400_BAD_REQUEST
    mock_email.assert_called_once()


@pytest.mark.asyncio
async def test_register_invalid_email(client):
    response = await client.post(
        "/auth/register",
        json={
            "email": "invalid-email",
            "password": "StrongPassword123"
        }
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


@pytest.mark.asyncio
async def test_register_missing_email(client):
    response = await client.post(
        "/auth/register",
        json={
            "password": "StrongPassword123"
        }
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


@pytest.mark.asyncio
async def test_register_missing_password(client):
    response = await client.post(
        "/auth/register",
        json={
            "email": "missingpassword@example.com"
        }
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

@pytest.mark.asyncio
async def test_login_success(client,create_user):
    user = await create_user()

    response = await client.post(
        "/auth/login",
        data={
            "username": user.email,
            "password": "StrongPassword123",
        },
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]
    assert response.json()["refresh_token"]


@pytest.mark.asyncio
async def test_login_wrong_password(client,create_user):
    user = await create_user()

    response = await client.post(
        "/auth/login",
        data={
            "username": user.email,
            "password": "WrongPassword123",
        },
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.asyncio
async def test_login_nonexistent_user(client):
    response = await client.post(
        "/auth/login",
        data={
            "username": "nonexistent@example.com",
            "password": "StrongPassword123",
        },
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.asyncio
async def test_login_unverified_user(client,create_user):
    user = await create_user(is_email_verified=False)

    response = await client.post(
        "/auth/login",
        data={
            "username": user.email,
            "password": "StrongPassword123",
        },
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.asyncio
async def test_login_inactive_user(client,create_user):
    user = await create_user(is_active=False)

    response = await client.post(
        "/auth/login",
        data={
            "username": user.email,
            "password": "StrongPassword123",
        },
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN

@pytest.mark.asyncio
async def test_refresh_success(client,create_user):
    user = await create_user()

    login_response = await client.post(
        "/auth/login",
        data={
            "username": user.email,
            "password": "StrongPassword123",
        },
    )

    old_refresh_token = login_response.json()["refresh_token"]

    response = await client.post(
        "/auth/refresh",
        json={"refresh_token": old_refresh_token},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["access_token"]
    assert response.json()["refresh_token"]
    assert response.json()["refresh_token"] != old_refresh_token


@pytest.mark.asyncio
async def test_refresh_invalid_token(client):
    response = await client.post(
        "/auth/refresh",
        json={"refresh_token": "invalid-token"},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.asyncio
async def test_refresh_token_reuse(client,create_user):
    user = await create_user()

    login_response = await client.post(
        "/auth/login",
        data={
            "username": user.email,
            "password": "StrongPassword123",
        },
    )

    old_refresh_token = login_response.json()["refresh_token"]

    first_response = await client.post(
        "/auth/refresh",
        json={"refresh_token": old_refresh_token},
    )

    second_response = await client.post(
        "/auth/refresh",
        json={"refresh_token": old_refresh_token},
    )

    assert first_response.status_code == status.HTTP_200_OK
    assert second_response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.asyncio
async def test_refresh_with_access_token(client,create_user):
    user = await create_user()

    login_response = await client.post(
        "/auth/login",
        data={
            "username": user.email,
            "password": "StrongPassword123",
        },
    )

    access_token = login_response.json()["access_token"]

    response = await client.post(
        "/auth/refresh",
        json={"refresh_token": access_token},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.asyncio
async def test_refresh_inactive_user(client,create_user,db_session):
    user = await create_user()

    login_response = await client.post(
        "/auth/login",
        data={
            "username": user.email,
            "password": "StrongPassword123",
        },
    )

    refresh_token = login_response.json()["refresh_token"]

    user.is_active = False
    await db_session.commit()

    response = await client.post(
        "/auth/refresh",
        json={"refresh_token": refresh_token},
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.asyncio
async def test_refresh_unverified_user(client,create_user,db_session):
    user = await create_user()

    login_response = await client.post(
        "/auth/login",
        data={
            "username": user.email,
            "password": "StrongPassword123",
        },
    )

    refresh_token = login_response.json()["refresh_token"]

    user.is_email_verified = False
    await db_session.commit()

    response = await client.post(
        "/auth/refresh",
        json={"refresh_token": refresh_token},
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN

@pytest.mark.asyncio
async def test_logout_success(client,create_user):
    user = await create_user()

    login_response = await client.post(
        "/auth/login",
        data={"username": user.email, "password": "StrongPassword123"},
    )

    refresh_token = login_response.json()["refresh_token"]

    response = await client.post(
        "/auth/logout",
        json={"refresh_token": refresh_token},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["message"] == "Logged out successfully"

    reuse_response = await client.post(
        "/auth/refresh",
        json={"refresh_token": refresh_token},
    )

    assert reuse_response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.asyncio
async def test_logout_invalid_token(client):
    response = await client.post(
        "/auth/logout",
        json={"refresh_token": "invalid-token"},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.asyncio
async def test_logout_already_revoked_token(client,create_user):
    user = await create_user()

    login_response = await client.post(
        "/auth/login",
        data={"username": user.email, "password": "StrongPassword123"},
    )

    refresh_token = login_response.json()["refresh_token"]

    first_response = await client.post(
        "/auth/logout",
        json={"refresh_token": refresh_token},
    )

    second_response = await client.post(
        "/auth/logout",
        json={"refresh_token": refresh_token},
    )

    assert first_response.status_code == status.HTTP_200_OK
    assert second_response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.asyncio
async def test_logout_with_access_token(client,create_user):
    user = await create_user()

    login_response = await client.post(
        "/auth/login",
        data={"username": user.email, "password": "StrongPassword123"},
    )

    access_token = login_response.json()["access_token"]

    response = await client.post(
        "/auth/logout",
        json={"refresh_token": access_token},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED

#Verify
@pytest.mark.asyncio
async def test_verify_email_success(client,create_user,db_session):
    user = await create_user(is_email_verified=False)

    token, token_hash = create_email_verification_token()

    db_token = EmailVerificationToken(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
    )

    db_session.add(db_token)
    await db_session.commit()

    response = await client.post(
        "/auth/verify-email",
        json={"token": token},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["message"] == "Email verified successfully"

    await db_session.refresh(user)
    await db_session.refresh(db_token)

    assert user.is_email_verified is True
    assert db_token.used_at is not None


@pytest.mark.asyncio
async def test_verify_email_invalid_token(client):
    response = await client.post(
        "/auth/verify-email",
        json={"token": "invalid-token"},
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.asyncio
async def test_verify_email_expired_token(client,create_user,db_session):
    user = await create_user(is_email_verified=False)

    token, token_hash = create_email_verification_token()

    db_token = EmailVerificationToken(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
    )

    db_session.add(db_token)
    await db_session.commit()

    response = await client.post(
        "/auth/verify-email",
        json={"token": token},
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.asyncio
async def test_verify_email_token_reuse(client,create_user,db_session):
    user = await create_user(is_email_verified=False)

    token, token_hash = create_email_verification_token()

    db_token = EmailVerificationToken(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
    )

    db_session.add(db_token)
    await db_session.commit()

    first_response = await client.post(
        "/auth/verify-email",
        json={"token": token},
    )

    second_response = await client.post(
        "/auth/verify-email",
        json={"token": token},
    )

    assert first_response.status_code == status.HTTP_200_OK
    assert second_response.status_code == status.HTTP_400_BAD_REQUEST

@pytest.mark.asyncio
@patch("app.services.auth_service.send_email_task.delay")
async def test_resend_verification_success(mock_email,client,create_user,db_session):
    user = await create_user(is_email_verified=False)

    old_token, old_hash = create_email_verification_token()

    old_db_token = EmailVerificationToken(
        user_id=user.id,
        token_hash=old_hash,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
    )

    db_session.add(old_db_token)
    await db_session.commit()

    response = await client.post(
        "/auth/resend-verification",
        json={"email": user.email},
    )

    assert response.status_code == status.HTTP_200_OK
    mock_email.assert_called_once()

    await db_session.refresh(old_db_token)
    assert old_db_token.used_at is not None


@pytest.mark.asyncio
@patch("app.services.auth_service.send_email_task.delay")
async def test_resend_verification_unknown_email(mock_email,client):
    response = await client.post(
        "/auth/resend-verification",
        json={"email": "unknown@example.com"},
    )

    assert response.status_code == status.HTTP_200_OK
    mock_email.assert_not_called()


@pytest.mark.asyncio
@patch("app.services.auth_service.send_email_task.delay")
async def test_resend_verification_already_verified(mock_email,client,create_user):
    user = await create_user(is_email_verified=True)

    response = await client.post(
        "/auth/resend-verification",
        json={"email": user.email},
    )

    assert response.status_code == status.HTTP_200_OK
    mock_email.assert_not_called()

#Password_Setting
@pytest.mark.asyncio
@patch("app.services.auth_service.send_email_task.delay")
async def test_forgot_password_success(mock_email,client,create_user):
    user = await create_user()

    response = await client.post(
        "/auth/forgot-password",
        json={"email": user.email},
    )

    assert response.status_code == status.HTTP_200_OK
    mock_email.assert_called_once()

@pytest.mark.asyncio
@patch("app.services.auth_service.send_email_task.delay")
async def test_forgot_password_unknown_email(mock_email, client):
    response = await client.post(
        "/auth/forgot-password",
        json={"email": "unknown@example.com"},
    )

    assert response.status_code == status.HTTP_200_OK
    mock_email.assert_not_called()

@pytest.mark.asyncio
@patch("app.services.auth_service.send_email_task.delay")
async def test_forgot_password_unverified_user(mock_email,client,create_user):
    user = await create_user(is_email_verified=False)

    response = await client.post(
        "/auth/forgot-password",
        json={"email": user.email},
    )

    assert response.status_code == status.HTTP_200_OK
    mock_email.assert_not_called()

@pytest.mark.asyncio
async def test_reset_password_success(client,db_session,create_user):
    user = await create_user()

    raw_token, token_hash = create_password_reset_token()

    reset_token = PasswordResetToken(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )

    db_session.add(reset_token)
    await db_session.flush()

    old_password_hash = user.hashed_password

    response = await client.post(
        "/auth/reset-password",
        json={
            "token": raw_token,
            "new_password": "NewStrongPassword123",
        },
    )

    assert response.status_code == status.HTTP_200_OK
    assert user.hashed_password != old_password_hash
    assert verify_password("NewStrongPassword123", user.hashed_password)
    assert reset_token.used_at is not None

#Token
@pytest.mark.asyncio
async def test_reset_password_success(client,db_session,create_user):
    user = await create_user()

    raw_token, token_hash = create_password_reset_token()

    reset_token = PasswordResetToken(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )

    db_session.add(reset_token)
    await db_session.flush()

    old_password_hash = user.hashed_password

    response = await client.post(
        "/auth/reset-password",
        json={
            "token": raw_token,
            "new_password": "NewStrongPassword123",
        },
    )

    assert response.status_code == status.HTTP_200_OK
    assert user.hashed_password != old_password_hash
    assert verify_password("NewStrongPassword123", user.hashed_password)
    assert reset_token.used_at is not None

@pytest.mark.asyncio
async def test_reset_password_expired_token(client,db_session,create_user):
    user = await create_user()

    raw_token, token_hash = create_password_reset_token()

    reset_token = PasswordResetToken(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
    )

    db_session.add(reset_token)
    await db_session.flush()

    response = await client.post(
        "/auth/reset-password",
        json={
            "token": raw_token,
            "new_password": "NewStrongPassword123",
        },
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert reset_token.used_at is None

@pytest.mark.asyncio
async def test_reset_password_inactive_user(client,db_session,create_user):
    user = await create_user(is_active=False)

    raw_token, token_hash = create_password_reset_token()

    reset_token = PasswordResetToken(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )

    db_session.add(reset_token)
    await db_session.flush()

    old_password_hash = user.hashed_password

    response = await client.post(
        "/auth/reset-password",
        json={
            "token": raw_token,
            "new_password": "NewStrongPassword123",
        },
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert user.hashed_password == old_password_hash
    assert reset_token.used_at is None