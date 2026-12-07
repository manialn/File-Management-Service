import os

os.environ["ENV_FILE"] = ".env.test"

import pytest_asyncio
from uuid import uuid4
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool
from app.core.config import settings
from app.core.redis import get_rate_limiter
from app.core.security import hash_password
from app.database import Base, get_db
from app.main import app
from app.models import User,File,FileStatus,FileVersion


@pytest_asyncio.fixture(scope="session")
async def test_engine():
    engine = create_async_engine(
        settings.DATABASE_URL,
        echo=False,
        poolclass=NullPool,
    )

    yield engine

    await engine.dispose()


@pytest_asyncio.fixture(scope="session", autouse=True)
async def prepare_database(test_engine):
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def db_session(test_engine, prepare_database):
    async with test_engine.connect() as connection:
        transaction = await connection.begin()

        session = AsyncSession(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )

        try:
            yield session
        finally:
            await session.close()
            await transaction.rollback()


@pytest_asyncio.fixture
async def override_db(db_session):
    async def _override():
        yield db_session

    app.dependency_overrides[get_db] = _override

    yield

    app.dependency_overrides.clear()


@pytest_asyncio.fixture(scope="session", autouse=True)
async def app_lifespan():
    async with app.router.lifespan_context(app):
        yield


@pytest_asyncio.fixture(autouse=True)
async def clear_rate_limit(app_lifespan):
    redis = get_rate_limiter()

    await redis.flushdb()

    yield

    await redis.flushdb()


@pytest_asyncio.fixture
async def client(app_lifespan, clear_rate_limit, override_db):
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as test_client:
        yield test_client


@pytest_asyncio.fixture
async def create_user(db_session):
    async def _create_user(
        email=None,
        password="StrongPassword123",
        is_active=True,
        is_email_verified=True,
    ):
        user = User(
            email=email or f"{uuid4().hex[:8]}@example.com",
            hashed_password=hash_password(password),
            is_active=is_active,
            is_email_verified=is_email_verified,
        )

        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)

        return user

    return _create_user


# File fixtures

@pytest_asyncio.fixture
async def create_file(db_session):
    async def _create_file(
        user,
        filename="test_file.pdf",
        status=FileStatus.ACTIVE,
        deleted_at=None,
    ):
        file = File(
            user_id=user.id,
            filename=filename,
            status=status,
            deleted_at=deleted_at,
        )

        db_session.add(file)
        await db_session.commit()
        await db_session.refresh(file)

        return file

    return _create_file


@pytest_asyncio.fixture
async def create_file_version(db_session):
    async def _create_file_version(
        file,
        version_number=1,
        storage_key=None,
        content_type="application/pdf",
        file_size=1024,
        checksum="test_checksum",
    ):
        version = FileVersion(
            file_id=file.id,
            version_number=version_number,
            storage_key=storage_key or f"{file.id}/version_{version_number}.pdf",
            content_type=content_type,
            file_size=file_size,
            checksum=checksum,
        )

        db_session.add(version)
        await db_session.commit()
        await db_session.refresh(version)

        return version

    return _create_file_version


# Storage mocks


@pytest_asyncio.fixture
async def mock_storage(monkeypatch):
    upload_mock = AsyncMock(return_value=None)
    download_mock = AsyncMock(return_value=b"test file content")
    delete_mock = AsyncMock(return_value=None)

    for service in (
        "app.services.files_service",
        "app.services.file_versions_service",
    ):
        monkeypatch.setattr(f"{service}.storage_upload_file", upload_mock)
        monkeypatch.setattr(f"{service}.storage_download_file", download_mock)
        monkeypatch.setattr(f"{service}.storage_delete_file", delete_mock)

    return {
        "upload": upload_mock,
        "download": download_mock,
        "delete": delete_mock,
    }

