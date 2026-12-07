from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.routers.auth import router as auth_router
from app.routers.users import router as users_router
from app.routers.files import router as files_router
from app.routers.file_versions import router as file_versioning

from app.core.redis import init_redis, close_redis
from app.core.logger import setup_logging
from app.storage.bucket_manager import ensure_buckets


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()

    await init_redis()
    await ensure_buckets()

    yield

    await close_redis()


app = FastAPI(
    title="File Processing Service",
    lifespan=lifespan)


@app.get("/")
async def root():
    return {"message": "File Processing Service is running"}


@app.get("/health")
async def health():
    return {"status": "ok"}


app.include_router(auth_router)
app.include_router(users_router)
app.include_router(files_router)
app.include_router(file_versioning)