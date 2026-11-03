from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.core.redis import init_redis,close_redis


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_redis()

    yield

    await close_redis()


app = FastAPI(
    title="File Processing Service",
    lifespan=lifespan,
)


@app.get("/")
async def root():
    return {"message": "File Processing Service is running"}


@app.get("/health")
async def health():
    return {"status": "ok"}