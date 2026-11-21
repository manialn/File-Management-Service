from typing import Annotated
from uuid import UUID
from jose import jwt,JWTError
from fastapi import Depends,HTTPException,status
from fastapi.security import OAuth2PasswordRequestForm,OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.core.config import settings
from app.models import User


#db_dependency
db_dependency = Annotated[AsyncSession,Depends(get_db)]

#form
form_data = Annotated[OAuth2PasswordRequestForm,Depends()]

passwordbearer = OAuth2PasswordBearer(
    tokenUrl="/auth/login"
)


# user_dependency
async def get_current_access(token: Annotated[str, Depends(passwordbearer)],db: db_dependency):
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM]
        )

        user_id = UUID(payload.get("sub"))

        if payload.get("type") != "access":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,detail="Invalid token type",headers={"WWW-Authenticate": "Bearer"})

    except (JWTError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,detail="Invalid or expired token",headers={"WWW-Authenticate": "Bearer"})

    result = await db.execute(
        select(User).where(User.id == user_id)
    )
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,detail="User not found",headers={"WWW-Authenticate": "Bearer"})

    if not user.is_active or not user.is_email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,detail="Account is inactive or email is not verified")

    return user


user_dependency = Annotated[User, Depends(get_current_access)]