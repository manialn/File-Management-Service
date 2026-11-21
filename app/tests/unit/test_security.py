import hashlib
import pytest
from datetime import timedelta,datetime,timezone
from jose import jwt
from uuid import uuid4
from fastapi import HTTPException
from app.core.config import settings
from app.core.security import (
    hash_password,verify_password,
)
from app.core.token import (
    create_access_token,create_refresh_token,
    verify_refresh_token,create_email_verification_token,create_password_reset_token
)


# ---------- Password Hashing ----------

def test_hash_password():
    password = "StrongPassword123"

    hashed_password = hash_password(password)

    assert hashed_password != password
    assert hashed_password


def test_verify_password_success():
    password = "StrongPassword123"
    hashed_password = hash_password(password)

    assert verify_password(password, hashed_password) is True


def test_verify_password_failure():
    hashed_password = hash_password("StrongPassword123")

    assert verify_password("WrongPassword123", hashed_password) is False


def test_hash_password_generates_different_hashes():
    password = "StrongPassword123"

    first_hash = hash_password(password)
    second_hash = hash_password(password)

    assert first_hash != second_hash


# ---------- Access Token ----------

def test_create_access_token():
    user_id = uuid4()
    expires_delta = timedelta(minutes=15)

    token = create_access_token(user_id, expires_delta)

    payload = jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
    )

    assert payload["sub"] == str(user_id)
    assert payload["type"] == "access"
    assert "exp" in payload


# ---------- Refresh Token ----------

def test_create_refresh_token():
    user_id = uuid4()
    expires_delta = timedelta(days=7)

    token, jti, token_family, expires_at = create_refresh_token(
        user_id,
        expires_delta,
    )

    assert isinstance(token, str)
    assert jti is not None
    assert token_family is not None
    assert expires_at.tzinfo is not None


def test_verify_refresh_token():
    user_id = uuid4()

    token, jti, token_family, expires_at = create_refresh_token(
        user_id,
        timedelta(days=7),
    )

    verified_user_id, verified_jti, verified_family, verified_exp = (
        verify_refresh_token(token)
    )

    assert verified_user_id == user_id
    assert verified_jti == jti
    assert verified_family == token_family
    assert int(verified_exp.timestamp()) == int(expires_at.timestamp())


def test_verify_invalid_refresh_token():
    with pytest.raises(HTTPException) as exc_info:
        verify_refresh_token("invalid-token")

    assert exc_info.value.status_code == 401


def test_verify_access_token_as_refresh_token():
    access_token = create_access_token(
        uuid4(),
        timedelta(minutes=15),
    )

    with pytest.raises(HTTPException) as exc_info:
        verify_refresh_token(access_token)

    assert exc_info.value.status_code == 401


def test_verify_expired_refresh_token():
    token, _, _, _ = create_refresh_token(
        uuid4(),
        timedelta(seconds=-1),
    )

    with pytest.raises(HTTPException) as exc_info:
        verify_refresh_token(token)

    assert exc_info.value.status_code == 401


def test_verify_refresh_token_with_invalid_payload():
    token = jwt.encode(
        {
            "sub": "invalid-uuid",
            "type": "refresh",
            "jti": str(uuid4()),
            "family": str(uuid4()),
            "exp": datetime.now(timezone.utc) + timedelta(days=1),
        },
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )

    with pytest.raises(HTTPException) as exc_info:
        verify_refresh_token(token)

    assert exc_info.value.status_code == 401


# ---------- Email Verification Token ----------

def test_create_email_verification_token():
    token, token_hash = create_email_verification_token()

    assert isinstance(token, str)
    assert token
    assert token_hash == hashlib.sha256(token.encode()).hexdigest()


def test_email_verification_tokens_are_unique():
    first_token, first_hash = create_email_verification_token()
    second_token, second_hash = create_email_verification_token()

    assert first_token != second_token
    assert first_hash != second_hash


# ---------- Password Reset Token ----------

def test_create_password_reset_token():
    token, token_hash = create_password_reset_token()

    assert isinstance(token, str)
    assert token
    assert token_hash == hashlib.sha256(token.encode()).hexdigest()


def test_password_reset_tokens_are_unique():
    first_token, first_hash = create_password_reset_token()
    second_token, second_hash = create_password_reset_token()

    assert first_token != second_token
    assert first_hash != second_hash
