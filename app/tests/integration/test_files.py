import hashlib
from io import BytesIO
from uuid import uuid4
import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import select
from starlette.datastructures import Headers

from app.core.config import settings
from app.core.enums import FileStatus
from app.models import File, FileVersion
from app.services.files_service import (
    upload_file_service,
    get_files_service,
    download_file_service,
    delete_file_service,
)


def make_upload_file(filename="test.pdf", content=b"test content", content_type=None):
    return UploadFile(
        filename=filename,
        file=BytesIO(content),
        headers=Headers({
            "content-type": content_type or settings.allowed_file_types_list[0]
        }),
    )


# Upload

@pytest.mark.asyncio
async def test_upload_file_success(db_session, create_user, mock_storage):
    user = await create_user()
    content = b"test content"
    content_type = settings.allowed_file_types_list[0]

    result = await upload_file_service(
        make_upload_file(content=content, content_type=content_type),
        user,
        db_session,
    )

    assert result.filename == "test.pdf"
    assert result.user_id == user.id
    assert result.status == FileStatus.ACTIVE

    versions = (await db_session.execute(
        select(FileVersion).where(FileVersion.file_id == result.id)
    )).scalars().all()

    assert len(versions) == 1
    assert versions[0].version_number == 1
    assert versions[0].file_size == len(content)
    assert versions[0].content_type == content_type
    assert versions[0].checksum == hashlib.sha256(content).hexdigest()

    mock_storage["upload"].assert_awaited_once()


@pytest.mark.asyncio
async def test_upload_file_without_filename(db_session, create_user, mock_storage):
    user = await create_user()

    with pytest.raises(HTTPException) as exc:
        await upload_file_service(make_upload_file(filename=""), user, db_session)

    assert exc.value.status_code == 400
    mock_storage["upload"].assert_not_awaited()


@pytest.mark.asyncio
async def test_upload_file_unsupported_type(db_session, create_user, mock_storage):
    user = await create_user()

    with pytest.raises(HTTPException) as exc:
        await upload_file_service(
            make_upload_file(content_type="application/unsupported"),
            user,
            db_session,
        )

    assert exc.value.status_code == 415
    mock_storage["upload"].assert_not_awaited()


@pytest.mark.asyncio
async def test_upload_file_empty(db_session, create_user, mock_storage):
    user = await create_user()

    with pytest.raises(HTTPException) as exc:
        await upload_file_service(make_upload_file(content=b""), user, db_session)

    assert exc.value.status_code == 400
    mock_storage["upload"].assert_not_awaited()


@pytest.mark.asyncio
async def test_upload_file_too_large(db_session, create_user, mock_storage):
    user = await create_user()
    content = b"x" * (settings.max_upload_size_bytes + 1)

    with pytest.raises(HTTPException) as exc:
        await upload_file_service(make_upload_file(content=content), user, db_session)

    assert exc.value.status_code == 413
    mock_storage["upload"].assert_not_awaited()


# List

@pytest.mark.asyncio
async def test_get_files_success(db_session, create_user, create_file):
    user = await create_user()
    await create_file(user, filename="first.pdf")
    await create_file(user, filename="second.pdf")

    result = await get_files_service(user, db_session, page=1, page_size=10)

    assert result["total"] == 2
    assert len(result["items"]) == 2


@pytest.mark.asyncio
async def test_get_files_search(db_session, create_user, create_file):
    user = await create_user()
    await create_file(user, filename="report.pdf")
    await create_file(user, filename="image.png")

    result = await get_files_service(
        user, db_session, page=1, page_size=10, search="report"
    )

    assert result["total"] == 1
    assert result["items"][0].filename == "report.pdf"


@pytest.mark.asyncio
async def test_get_files_pagination(db_session, create_user, create_file):
    user = await create_user()

    for index in range(5):
        await create_file(user, filename=f"file_{index}.pdf")

    result = await get_files_service(user, db_session, page=2, page_size=2)

    assert result["total"] == 5
    assert result["page"] == 2
    assert result["page_size"] == 2
    assert len(result["items"]) == 2


@pytest.mark.asyncio
async def test_get_files_excludes_other_users(db_session, create_user, create_file):
    user = await create_user()
    another_user = await create_user()

    await create_file(user, filename="mine.pdf")
    await create_file(another_user, filename="other.pdf")

    result = await get_files_service(user, db_session, page=1, page_size=10)

    assert result["total"] == 1
    assert result["items"][0].filename == "mine.pdf"


@pytest.mark.asyncio
async def test_get_files_excludes_deleted_files(db_session, create_user, create_file):
    user = await create_user()
    await create_file(user, filename="active.pdf")
    await create_file(user, filename="deleted.pdf", status=FileStatus.DELETED)

    result = await get_files_service(user, db_session, page=1, page_size=10)

    assert result["total"] == 1
    assert result["items"][0].filename == "active.pdf"


# Download

@pytest.mark.asyncio
async def test_download_file_success(
    db_session, create_user, create_file, create_file_version, mock_storage
):
    user = await create_user()
    file = await create_file(user)
    version = await create_file_version(file)

    result = await download_file_service(file.id, user, db_session)

    assert result.body == b"test file content"
    assert result.media_type == version.content_type
    assert result.headers["content-disposition"] == (
        f'attachment; filename="{file.filename}"'
    )
    mock_storage["download"].assert_awaited_once_with(
        settings.MINIO_BUCKET, version.storage_key
    )


@pytest.mark.asyncio
async def test_download_file_uses_latest_version(
    db_session, create_user, create_file, create_file_version, mock_storage
):
    user = await create_user()
    file = await create_file(user)

    await create_file_version(file, version_number=1)
    latest = await create_file_version(file, version_number=2)

    await download_file_service(file.id, user, db_session)

    mock_storage["download"].assert_awaited_once_with(
        settings.MINIO_BUCKET, latest.storage_key
    )


@pytest.mark.asyncio
async def test_download_file_not_found(db_session, create_user, mock_storage):
    user = await create_user()

    with pytest.raises(HTTPException) as exc:
        await download_file_service(uuid4(), user, db_session)

    assert exc.value.status_code == 404
    mock_storage["download"].assert_not_awaited()


@pytest.mark.asyncio
async def test_download_file_other_user(
    db_session, create_user, create_file, create_file_version, mock_storage
):
    user = await create_user()
    another_user = await create_user()
    file = await create_file(another_user)
    await create_file_version(file)

    with pytest.raises(HTTPException) as exc:
        await download_file_service(file.id, user, db_session)

    assert exc.value.status_code == 404
    mock_storage["download"].assert_not_awaited()


@pytest.mark.asyncio
async def test_download_file_storage_error(
    db_session, create_user, create_file, create_file_version, mock_storage
):
    user = await create_user()
    file = await create_file(user)
    await create_file_version(file)
    mock_storage["download"].side_effect = Exception("Storage unavailable")

    with pytest.raises(HTTPException) as exc:
        await download_file_service(file.id, user, db_session)

    assert exc.value.status_code == 503


# Delete

@pytest.mark.asyncio
async def test_delete_file_success(
    db_session, create_user, create_file, create_file_version, mock_storage
):
    user = await create_user()
    file = await create_file(user)
    version = await create_file_version(file)

    await delete_file_service(file.id, user, db_session)

    await db_session.refresh(file)

    assert file.status == FileStatus.DELETED
    assert file.deleted_at is not None
    assert await db_session.get(FileVersion, version.id) is not None
    mock_storage["delete"].assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_file_not_found(db_session, create_user):
    user = await create_user()

    with pytest.raises(HTTPException) as exc:
        await delete_file_service(uuid4(), user, db_session)

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_delete_file_other_user(db_session, create_user, create_file):
    user = await create_user()
    another_user = await create_user()
    file = await create_file(another_user)

    with pytest.raises(HTTPException) as exc:
        await delete_file_service(file.id, user, db_session)

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_delete_file_twice(db_session, create_user, create_file):
    user = await create_user()
    file = await create_file(user)

    await delete_file_service(file.id, user, db_session)

    with pytest.raises(HTTPException) as exc:
        await delete_file_service(file.id, user, db_session)

    assert exc.value.status_code == 404
