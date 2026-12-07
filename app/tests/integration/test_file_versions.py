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
from app.services.file_versions_service import (
    get_file_versions_service,
    create_file_version_service,
    download_file_version_service,
    compare_file_versions_service,
)


def make_upload_file(filename="test.pdf", content=b"test content", content_type=None):
    return UploadFile(
        filename=filename,
        file=BytesIO(content),
        headers=Headers({
            "content-type": content_type or settings.allowed_file_types_list[0]
        }),
    )


# Get File Versions

@pytest.mark.asyncio
async def test_get_file_versions_success(db_session, create_user, create_file, create_file_version):
    user = await create_user()
    file = await create_file(user)

    await create_file_version(file, version_number=1)
    await create_file_version(file, version_number=2)
    await create_file_version(file, version_number=3)

    result = await get_file_versions_service(file.id, user, db_session, 1, 10)

    assert result["total"] == 3
    assert result["page"] == 1
    assert result["page_size"] == 10
    assert len(result["items"]) == 3
    assert [item.version_number for item in result["items"]] == [3, 2, 1]


@pytest.mark.asyncio
async def test_get_file_versions_pagination(db_session, create_user, create_file, create_file_version):
    user = await create_user()
    file = await create_file(user)

    for version_number in range(1, 6):
        await create_file_version(file, version_number=version_number)

    result = await get_file_versions_service(file.id, user, db_session, 2, 2)

    assert result["total"] == 5
    assert result["page"] == 2
    assert result["page_size"] == 2
    assert [item.version_number for item in result["items"]] == [3, 2]


@pytest.mark.asyncio
async def test_get_file_versions_empty(db_session, create_user, create_file):
    user = await create_user()
    file = await create_file(user)

    result = await get_file_versions_service(file.id, user, db_session, 1, 10)

    assert result["total"] == 0
    assert result["items"] == []


@pytest.mark.asyncio
async def test_get_file_versions_file_not_found(db_session, create_user):
    user = await create_user()

    with pytest.raises(HTTPException) as exc:
        await get_file_versions_service(uuid4(), user, db_session, 1, 10)

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_get_file_versions_other_user(db_session, create_user, create_file):
    owner = await create_user()
    other_user = await create_user()
    file = await create_file(owner)

    with pytest.raises(HTTPException) as exc:
        await get_file_versions_service(file.id, other_user, db_session, 1, 10)

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_get_file_versions_deleted_file(db_session, create_user, create_file):
    user = await create_user()
    file = await create_file(user, status=FileStatus.DELETED)

    with pytest.raises(HTTPException) as exc:
        await get_file_versions_service(file.id, user, db_session, 1, 10)

    assert exc.value.status_code == 404


# Create File Version

@pytest.mark.asyncio
async def test_create_file_version_success(db_session, create_user, create_file, mock_storage):
    user = await create_user()
    file = await create_file(user)
    content = b"new version content"
    content_type = settings.allowed_file_types_list[0]

    result = await create_file_version_service(
        file.id,
        make_upload_file(content=content, content_type=content_type),
        user,
        db_session,
    )

    assert result.file_id == file.id
    assert result.version_number == 1
    assert result.content_type == content_type
    assert result.file_size == len(content)
    assert result.checksum == hashlib.sha256(content).hexdigest()
    assert result.storage_key.startswith(f"{user.id}/{file.id}/")

    mock_storage["upload"].assert_awaited_once()


@pytest.mark.asyncio
async def test_create_file_version_increment_number(db_session, create_user, create_file, create_file_version, mock_storage):
    user = await create_user()
    file = await create_file(user)

    await create_file_version(file, version_number=1)
    await create_file_version(file, version_number=2)

    result = await create_file_version_service(
        file.id,
        make_upload_file(),
        user,
        db_session,
    )

    assert result.version_number == 3
    mock_storage["upload"].assert_awaited_once()


@pytest.mark.asyncio
async def test_create_file_version_file_not_found(db_session, create_user, mock_storage):
    user = await create_user()

    with pytest.raises(HTTPException) as exc:
        await create_file_version_service(
            uuid4(),
            make_upload_file(),
            user,
            db_session,
        )

    assert exc.value.status_code == 404
    mock_storage["upload"].assert_not_awaited()


@pytest.mark.asyncio
async def test_create_file_version_other_user(db_session, create_user, create_file, mock_storage):
    owner = await create_user()
    other_user = await create_user()
    file = await create_file(owner)

    with pytest.raises(HTTPException) as exc:
        await create_file_version_service(
            file.id,
            make_upload_file(),
            other_user,
            db_session,
        )

    assert exc.value.status_code == 404
    mock_storage["upload"].assert_not_awaited()


@pytest.mark.asyncio
async def test_create_file_version_deleted_file(db_session, create_user, create_file, mock_storage):
    user = await create_user()
    file = await create_file(user, status=FileStatus.DELETED)

    with pytest.raises(HTTPException) as exc:
        await create_file_version_service(
            file.id,
            make_upload_file(),
            user,
            db_session,
        )

    assert exc.value.status_code == 404
    mock_storage["upload"].assert_not_awaited()


@pytest.mark.asyncio
async def test_create_file_version_empty_filename(db_session, create_user, create_file, mock_storage):
    user = await create_user()
    file = await create_file(user)

    with pytest.raises(HTTPException) as exc:
        await create_file_version_service(
            file.id,
            make_upload_file(filename=""),
            user,
            db_session,
        )

    assert exc.value.status_code == 400
    mock_storage["upload"].assert_not_awaited()


@pytest.mark.asyncio
async def test_create_file_version_unsupported_type(db_session, create_user, create_file, mock_storage):
    user = await create_user()
    file = await create_file(user)

    with pytest.raises(HTTPException) as exc:
        await create_file_version_service(
            file.id,
            make_upload_file(content_type="application/unsupported"),
            user,
            db_session,
        )

    assert exc.value.status_code == 415
    mock_storage["upload"].assert_not_awaited()


@pytest.mark.asyncio
async def test_create_file_version_empty_content(db_session, create_user, create_file, mock_storage):
    user = await create_user()
    file = await create_file(user)

    with pytest.raises(HTTPException) as exc:
        await create_file_version_service(
            file.id,
            make_upload_file(content=b""),
            user,
            db_session,
        )

    assert exc.value.status_code == 400
    mock_storage["upload"].assert_not_awaited()


@pytest.mark.asyncio
async def test_create_file_version_too_large(db_session, create_user, create_file, mock_storage):
    user = await create_user()
    file = await create_file(user)
    content = b"x" * (settings.max_upload_size_bytes + 1)

    with pytest.raises(HTTPException) as exc:
        await create_file_version_service(
            file.id,
            make_upload_file(content=content),
            user,
            db_session,
        )

    assert exc.value.status_code == 413
    mock_storage["upload"].assert_not_awaited()


# Download File Version

@pytest.mark.asyncio
async def test_download_file_version_success(db_session, create_user, create_file, create_file_version, mock_storage):
    user = await create_user()
    file = await create_file(user)
    version = await create_file_version(file)

    result = await download_file_version_service(
        file.id,
        version.id,
        user,
        db_session,
    )

    assert result.body == b"test file content"
    assert result.media_type == version.content_type
    assert result.headers["content-disposition"] == f'attachment; filename="{file.filename}"'

    mock_storage["download"].assert_awaited_once_with(
        settings.MINIO_BUCKET,
        version.storage_key,
    )


@pytest.mark.asyncio
async def test_download_file_version_not_found(db_session, create_user, create_file, mock_storage):
    user = await create_user()
    file = await create_file(user)

    with pytest.raises(HTTPException) as exc:
        await download_file_version_service(
            file.id,
            uuid4(),
            user,
            db_session,
        )

    assert exc.value.status_code == 404
    mock_storage["download"].assert_not_awaited()


@pytest.mark.asyncio
async def test_download_file_version_other_user(db_session, create_user, create_file, create_file_version, mock_storage):
    owner = await create_user()
    other_user = await create_user()
    file = await create_file(owner)
    version = await create_file_version(file)

    with pytest.raises(HTTPException) as exc:
        await download_file_version_service(
            file.id,
            version.id,
            other_user,
            db_session,
        )

    assert exc.value.status_code == 404
    mock_storage["download"].assert_not_awaited()


@pytest.mark.asyncio
async def test_download_file_version_deleted_file(db_session, create_user, create_file, create_file_version, mock_storage):
    user = await create_user()
    file = await create_file(user)
    version = await create_file_version(file)

    file.status = FileStatus.DELETED
    await db_session.commit()

    with pytest.raises(HTTPException) as exc:
        await download_file_version_service(
            file.id,
            version.id,
            user,
            db_session,
        )

    assert exc.value.status_code == 404
    mock_storage["download"].assert_not_awaited()


@pytest.mark.asyncio
async def test_download_file_version_storage_error(db_session, create_user, create_file, create_file_version, mock_storage):
    user = await create_user()
    file = await create_file(user)
    version = await create_file_version(file)

    mock_storage["download"].side_effect = Exception("Storage unavailable")

    with pytest.raises(HTTPException) as exc:
        await download_file_version_service(
            file.id,
            version.id,
            user,
            db_session,
        )

    assert exc.value.status_code == 503
    mock_storage["download"].assert_awaited_once()


# Compare File Versions

@pytest.mark.asyncio
async def test_compare_file_versions_success(db_session, create_user, create_file, create_file_version):
    user = await create_user()
    file = await create_file(user)

    await create_file_version(
        file,
        version_number=1,
        file_size=1024,
        checksum="checksum_a",
        content_type="application/pdf",
    )
    await create_file_version(
        file,
        version_number=2,
        file_size=2048,
        checksum="checksum_b",
        content_type="application/pdf",
    )

    result = await compare_file_versions_service(
        file.id,
        user,
        db_session,
        1,
        2,
    )

    assert result["version_a"].version_number == 1
    assert result["version_b"].version_number == 2
    assert result["size_difference"] == 1024
    assert result["checksum_match"] is False
    assert result["content_type_match"] is True


@pytest.mark.asyncio
async def test_compare_file_versions_same_content(db_session, create_user, create_file, create_file_version):
    user = await create_user()
    file = await create_file(user)

    checksum = "same_checksum"

    await create_file_version(file, version_number=1, checksum=checksum)
    await create_file_version(file, version_number=2, checksum=checksum)

    result = await compare_file_versions_service(
        file.id,
        user,
        db_session,
        1,
        2,
    )

    assert result["checksum_match"] is True


@pytest.mark.asyncio
async def test_compare_file_versions_different_content_types(db_session, create_user, create_file, create_file_version):
    user = await create_user()
    file = await create_file(user)

    await create_file_version(
        file,
        version_number=1,
        content_type="application/pdf",
    )
    await create_file_version(
        file,
        version_number=2,
        content_type="image/png",
    )

    result = await compare_file_versions_service(
        file.id,
        user,
        db_session,
        1,
        2,
    )

    assert result["content_type_match"] is False


@pytest.mark.asyncio
async def test_compare_file_versions_negative_size_difference(db_session, create_user, create_file, create_file_version):
    user = await create_user()
    file = await create_file(user)

    await create_file_version(file, version_number=1, file_size=2048)
    await create_file_version(file, version_number=2, file_size=1024)

    result = await compare_file_versions_service(
        file.id,
        user,
        db_session,
        1,
        2,
    )

    assert result["size_difference"] == -1024


@pytest.mark.asyncio
async def test_compare_file_versions_file_not_found(db_session, create_user):
    user = await create_user()

    with pytest.raises(HTTPException) as exc:
        await compare_file_versions_service(
            uuid4(),
            user,
            db_session,
            1,
            2,
        )

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_compare_file_versions_missing_version(db_session, create_user, create_file, create_file_version):
    user = await create_user()
    file = await create_file(user)

    await create_file_version(file, version_number=1)

    with pytest.raises(HTTPException) as exc:
        await compare_file_versions_service(
            file.id,
            user,
            db_session,
            1,
            2,
        )

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_compare_file_versions_other_user(db_session, create_user, create_file):
    owner = await create_user()
    other_user = await create_user()
    file = await create_file(owner)

    with pytest.raises(HTTPException) as exc:
        await compare_file_versions_service(
            file.id,
            other_user,
            db_session,
            1,
            2,
        )

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_compare_file_versions_deleted_file(db_session, create_user, create_file):
    user = await create_user()
    file = await create_file(user, status=FileStatus.DELETED)

    with pytest.raises(HTTPException) as exc:
        await compare_file_versions_service(
            file.id,
            user,
            db_session,
            1,
            2,
        )

    assert exc.value.status_code == 404
