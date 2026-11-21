import os

os.environ["ENV_FILE"] = ".env.test"

from uuid import uuid4

import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.redis import get_rate_limiter
from app.core.security import hash_password
from app.database import Base, get_db
from app.main import app
from app.models import User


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
