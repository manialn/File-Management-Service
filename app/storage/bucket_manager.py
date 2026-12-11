import asyncio
from app.core.config import settings
from app.storage.minio_client import minio_client


def ensure_bucket(bucket_name: str):
    if not minio_client.bucket_exists(bucket_name):
        minio_client.make_bucket(bucket_name)


async def ensure_buckets():
    await asyncio.to_thread(ensure_bucket, settings.MINIO_BUCKET)
    await asyncio.to_thread(ensure_bucket, settings.MINIO_TEST_BUCKET)