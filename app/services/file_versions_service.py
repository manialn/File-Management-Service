import hashlib
from pathlib import Path
from uuid import UUID,uuid4
from fastapi import HTTPException,status,UploadFile,Response
from sqlalchemy import select,func
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.models import File,FileVersion,FileStatus
from app.storage.storage_service import upload_file as storage_upload_file
from app.storage.storage_service import delete_file as storage_delete_file
from app.storage.storage_service import download_file as storage_download_file
from app.core.logger import get_logger,log_calls

logger = get_logger(__name__)


@log_calls
async def get_file_versions_service(file_id: UUID,user,db: AsyncSession,page: int,page_size: int):
    logger.info("Fetching file versions | file_id=%s page=%s page_size=%s", file_id, page, page_size)

    result = await db.execute(
        select(File)
        .where(
            File.id == file_id,
            File.user_id == user.id,
            File.status == FileStatus.ACTIVE
        ))

    file = result.scalar_one_or_none()

    if not file:
        logger.warning("File versions retrieval rejected | file_id=%s reason=file_not_found_or_unauthorized", file_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,detail="File not found")

    query = select(FileVersion).where(FileVersion.file_id == file_id)

    total_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(total_query)

    offset = (page - 1) * page_size

    versions_query = (
        query
        .order_by(FileVersion.version_number.desc())
        .offset(offset)
        .limit(page_size)
    )

    result = await db.scalars(versions_query)
    items = result.all()

    logger.info(
        "File versions retrieved successfully | file_id=%s total=%s returned=%s page=%s",
        file_id, total or 0, len(items), page
    )

    return {
        "total": total or 0,
        "page": page,
        "page_size": page_size,
        "items": items
    }


@log_calls
async def create_file_version_service(file_id: UUID,file: UploadFile,user,db: AsyncSession):
    logger.info("Creating file version | file_id=%s", file_id)

    result = await db.execute(
        select(File).where(
            File.id == file_id,
            File.user_id == user.id,
            File.status == FileStatus.ACTIVE
        )
    )
    file_record = result.scalar_one_or_none()

    if not file_record:
        logger.warning("File version creation rejected | file_id=%s reason=file_not_found_or_unauthorized", file_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,detail="File not found")

    if not file.filename:
        logger.warning("File version creation rejected | file_id=%s reason=missing_filename", file_id)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,detail="Filename is required")

    if file.content_type not in settings.allowed_file_types_list:
        logger.warning(
            "File version creation rejected | file_id=%s reason=unsupported_content_type content_type=%s",
            file_id, file.content_type
        )
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,detail="Unsupported file type")

    file_data = await file.read(settings.max_upload_size_bytes + 1)

    if len(file_data) > settings.max_upload_size_bytes:
        logger.warning(
            "File version creation rejected | file_id=%s reason=file_too_large size=%s",
            file_id, len(file_data)
        )
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,detail="File size exceeds the allowed limit")

    if not file_data:
        logger.warning("File version creation rejected | file_id=%s reason=empty_file", file_id)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,detail="Empty files are not allowed")

    result = await db.execute(
        select(func.max(FileVersion.version_number)).where(
            FileVersion.file_id == file_id
        )
    )
    latest_version = result.scalar() or 0
    version_number = latest_version + 1

    filename = Path(file.filename).name
    checksum = hashlib.sha256(file_data).hexdigest()
    version_id = uuid4()
    extension = Path(filename).suffix
    object_key = f"{user.id}/{file_id}/{version_id}{extension}"

    new_version = FileVersion(
        id=version_id,
        file_id=file_id,
        version_number=version_number,
        storage_key=object_key,
        content_type=file.content_type,
        file_size=len(file_data),
        checksum=checksum
    )

    await storage_upload_file(
        settings.MINIO_BUCKET,
        object_key,
        file_data,
        file.content_type
    )

    logger.info(
        "File version uploaded to storage | file_id=%s version_id=%s version_number=%s size=%s",
        file_id, version_id, version_number, len(file_data)
    )

    try:
        db.add(new_version)
        await db.commit()
        await db.refresh(new_version)

    except Exception:
        logger.error(
            "File version database persistence failed | file_id=%s version_id=%s",
            file_id, version_id
        )
        await db.rollback()
        await storage_delete_file(settings.MINIO_BUCKET,object_key)
        logger.info("Temporary uploaded file deleted after database failure | file_id=%s version_id=%s", file_id, version_id)
        raise

    logger.info(
        "File version created successfully | file_id=%s version_id=%s version_number=%s size=%s",
        file_id, version_id, version_number, len(file_data)
    )

    return new_version


@log_calls
async def download_file_version_service(file_id: UUID,version_id: UUID,user,db: AsyncSession):
    logger.info(
        "Downloading file version | file_id=%s version_id=%s",
        file_id, version_id
    )

    result = await db.execute(
        select(FileVersion,File)
        .join(File,File.id == FileVersion.file_id)
        .where(
            File.id == file_id,
            FileVersion.id == version_id,
            File.user_id == user.id,
            File.status == FileStatus.ACTIVE
        ))

    record = result.first()

    if not record:
        logger.warning(
            "File version download rejected | file_id=%s version_id=%s reason=not_found_or_unauthorized",
            file_id, version_id
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,detail="File or version not found")

    file_version,file_record = record

    try:
        file_data = await storage_download_file(
            settings.MINIO_BUCKET,
            file_version.storage_key
        )
    except Exception:
        logger.exception(
            "File version storage download failed | file_id=%s version_id=%s",
            file_id, version_id
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,detail="File storage is unavailable")

    logger.info(
        "File version downloaded successfully | file_id=%s version_id=%s size=%s",
        file_id, version_id, len(file_data)
    )

    return Response(
        content=file_data,
        media_type=file_version.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{file_record.filename}"'
        }
    )


@log_calls
async def compare_file_versions_service(file_id: UUID,user,db: AsyncSession,version_a: int,version_b: int):
    logger.info(
        "Comparing file versions | file_id=%s version_a=%s version_b=%s",
        file_id, version_a, version_b
    )

    result = await db.execute(
        select(File).where(
            File.id == file_id,
            File.user_id == user.id,
            File.status == FileStatus.ACTIVE
        )
    )
    file = result.scalar_one_or_none()

    if not file:
        logger.warning("File version comparison rejected | file_id=%s reason=file_not_found_or_unauthorized", file_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,detail="File not found")

    result = await db.execute(
        select(FileVersion).where(
            FileVersion.file_id == file_id,
            FileVersion.version_number.in_([version_a,version_b])
        )
    )
    versions = result.scalars().all()

    versions_by_number = {version.version_number: version for version in versions}

    if version_a not in versions_by_number or version_b not in versions_by_number:
        logger.warning(
            "File version comparison rejected | file_id=%s version_a=%s version_b=%s reason=version_not_found",
            file_id, version_a, version_b
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,detail="Version not found")

    first_version = versions_by_number[version_a]
    second_version = versions_by_number[version_b]

    size_difference = second_version.file_size - first_version.file_size
    checksum_match = first_version.checksum == second_version.checksum
    content_type_match = first_version.content_type == second_version.content_type

    logger.info(
        "File versions compared successfully | file_id=%s version_a=%s version_b=%s size_difference=%s checksum_match=%s content_type_match=%s",
        file_id, version_a, version_b, size_difference, checksum_match, content_type_match
    )

    return {
        "version_a": first_version,
        "version_b": second_version,
        "size_difference": size_difference,
        "checksum_match": checksum_match,
        "content_type_match": content_type_match
    }
