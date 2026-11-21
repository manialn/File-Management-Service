import secrets
import hashlib
from uuid import UUID,uuid4
from jose import jwt,JWTError
from datetime import timedelta,datetime,timezone
from fastapi import HTTPException,status
from app.core.config import settings




def create_access_token(user_id : UUID, expires_delta: timedelta):
    encode = {"sub" : str(user_id)
              ,"type" : "access"}
    expires = datetime.now(timezone.utc) + expires_delta
    encode.update({"exp" : expires})
    return jwt.encode(encode,settings.SECRET_KEY,algorithm=settings.ALGORITHM)

def create_refresh_token(user_id: UUID,expires_delta: timedelta,token_family: UUID | None = None):
    jti = uuid4()
    token_family = token_family or uuid4()
    expires = datetime.now(timezone.utc) + expires_delta
    payload = {
        "sub": str(user_id),
        "type": "refresh",
        "jti": str(jti),
        "family": str(token_family),
        "exp": expires}

    token = jwt.encode(payload,settings.SECRET_KEY,algorithm=settings.ALGORITHM)

    return token, jti, token_family, expires

def verify_refresh_token(token: str):
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM]
        )

        if payload.get("type") != "refresh":
            raise ValueError("Invalid token type")

        user_id = UUID(payload["sub"])
        jti = UUID(payload["jti"])
        token_family = UUID(payload["family"])

        expires_at = datetime.fromtimestamp(
            payload["exp"],
            tz=timezone.utc
        )

        return user_id, jti, token_family, expires_at

    except (JWTError, ValueError, KeyError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,detail="Invalid or expired refresh token")

#email_token
def create_email_verification_token():
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    return token, token_hash

#password_token
def create_password_reset_token():
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    
    return token, token_hash