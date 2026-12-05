from fastapi import HTTPException,status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy import select,update,func
from app.models import User,RefreshToken,File
from app.core.security import verify_password,hash_password
from app.core.config import settings
from app.storage.storage_service import delete_file
from app.core.logger import get_logger,log_calls

logger = get_logger(__name__)


@log_calls
async def get_me_service(user: User):
    logger.info("User profile retrieved successfully")
    return user

@log_calls
async def change_password_service(user: User,current_password: str,
    new_password: str,db: AsyncSession):

    if not verify_password(current_password,user.hashed_password):
        logger.warning("Password change failed: incorrect current password")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,detail="Current password is incorrect")

    if verify_password(new_password,user.hashed_password):
        logger.warning("Password change failed: new password matches current password")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,detail="New password must be different from current password")

    user.hashed_password = hash_password(new_password)

    await db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user.id,
            RefreshToken.revoked_at.is_(None)
        )
        .values(revoked_at=func.now())
    )

    await db.commit()

    logger.info("Password changed successfully and active refresh tokens revoked")

    return {"message": "Password changed successfully"}

@log_calls
async def delete_user_service(user: User,db: AsyncSession):

    result = await db.execute(
        select(File)
        .options(selectinload(File.versions))
        .where(File.user_id == user.id)
    )
    files = result.scalars().all()

    deleted_objects = 0

    for file in files:
        for version in file.versions:
            await delete_file(settings.MINIO_BUCKET, version.storage_key)
            deleted_objects += 1

    await db.delete(user)
    await db.commit()

    logger.info(
        "User account deleted successfully | user_id=%s | files=%s | objects=%s",
        user.id,
        len(files),
        deleted_objects
    )

    return {"message": "Account deleted successfully"}