import hashlib
from pathlib import Path
from uuid import uuid4,UUID
from datetime import datetime,timezone
import logging
from fastapi import HTTPException,UploadFile,status
from fastapi.responses import Response
from sqlalchemy import select,func
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.enums import FileStatus
from app.models import File,FileVersion
from app.storage.storage_service import upload_file as storage_upload_file
from app.storage.storage_service import delete_file as storage_delete_file
from app.storage.storage_service import download_file as storage_download_file
from app.core.logger import log_calls


logger = logging.getLogger(__name__)


@log_calls
async def upload_file_service(file: UploadFile,user,db: AsyncSession):
    if not file.filename:
        logger.warning("File upload rejected: filename is missing")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,detail="Filename is required")

    if file.content_type not in settings.allowed_file_types_list:
        logger.warning("File upload rejected: unsupported content type=%s", file.content_type)
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,detail="Unsupported file type")

    file_data = await file.read(settings.max_upload_size_bytes + 1)

    if len(file_data) > settings.max_upload_size_bytes:
        logger.warning("File upload rejected: size limit exceeded, size=%s", len(file_data))
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,detail="File size exceeds the allowed limit")

    if not file_data:
        logger.warning("File upload rejected: empty file")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,detail="Empty files are not allowed")

    filename = Path(file.filename).name
    checksum = hashlib.sha256(file_data).hexdigest()

    file_id = uuid4()
    version_id = uuid4()

    extension = Path(filename).suffix
    object_key = f"{user.id}/{file_id}/{version_id}{extension}"

    new_file = File(
        id=file_id,
        user_id=user.id,
        filename=filename)

    new_version = FileVersion(
        id=version_id,
        file_id=file_id,
        version_number=1,
        storage_key=object_key,
        content_type=file.content_type,
        file_size=len(file_data),
        checksum=checksum)

    try:
        await storage_upload_file(
            settings.MINIO_BUCKET,
            object_key,
            file_data,
            file.content_type,
        )
        logger.info("File uploaded to storage: file_id=%s", file_id)

    except Exception:
        logger.exception("File storage upload failed: file_id=%s", file_id)
        raise

    try:
        db.add(new_file)
        db.add(new_version)
        await db.commit()
        await db.refresh(new_file)

    except Exception:
        await db.rollback()
        logger.exception("File database save failed: file_id=%s", file_id)

        try:
            await storage_delete_file(
                settings.MINIO_BUCKET,
                object_key)
            logger.info("Uploaded object cleanup completed: file_id=%s", file_id)
        except Exception:
            logger.exception("Uploaded object cleanup failed: file_id=%s", file_id)

        raise

    logger.info(
        "File upload completed: file_id=%s size=%s content_type=%s",
        file_id, len(file_data), file.content_type
    )

    return new_file



@log_calls
async def get_files_service(user,db: AsyncSession,
    page: int,page_size: int,search: str | None = None):

    query = select(File).where(
        File.user_id == user.id,
        File.status == FileStatus.ACTIVE
    )

    if search:
        query = query.where(File.filename.ilike(f"%{search}%"))

    total_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(total_query)

    offset = (page - 1) * page_size

    files_query = (
        query
        .order_by(File.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )

    result = await db.scalars(files_query)
    items = result.all()

    logger.info(
        "File list retrieved: user_id=%s total=%s page=%s page_size=%s returned=%s",
        user.id, total or 0, page, page_size, len(items)
    )

    return {
        "total": total or 0,
        "page": page,
        "page_size": page_size,
        "items": items}



@log_calls
async def download_file_service(file_id: UUID,user,db: AsyncSession):
    result = await db.execute(
        select(File,FileVersion)
        .join(FileVersion, File.id == FileVersion.file_id)
        .where(
            File.id == file_id,
            File.user_id == user.id,
            File.status == FileStatus.ACTIVE
        )
        .order_by(FileVersion.version_number.desc())
        .limit(1))

    file_record = result.first()

    if not file_record:
        logger.warning("File download rejected: file not found or inaccessible, file_id=%s", file_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,detail="File not found")

    file,file_version = file_record

    try:
        file_data = await storage_download_file(
            settings.MINIO_BUCKET,
            file_version.storage_key
        )
    except Exception:
        logger.exception("File storage download failed: file_id=%s", file_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,detail="File storage is unavailable")

    logger.info(
        "File download completed: file_id=%s version=%s size=%s",
        file_id, file_version.version_number, len(file_data)
    )

    return Response(
        content=file_data,
        media_type=file_version.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{file.filename}"'
        })



@log_calls
async def delete_file_service(file_id: UUID,user,db: AsyncSession):
    result = await db.execute(
        select(File).where(
            File.id == file_id,
            File.user_id == user.id,
            File.status == FileStatus.ACTIVE
        ))

    file = result.scalar_one_or_none()

    if not file:
        logger.warning("File deletion rejected: file not found or inaccessible, file_id=%s", file_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,detail="File not found")

    file.status = FileStatus.DELETED
    file.deleted_at = datetime.now(timezone.utc)

    await db.commit()

    logger.info("File soft-deleted successfully: file_id=%s", file_id)

