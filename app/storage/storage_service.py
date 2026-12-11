import asyncio
import io
from minio.error import S3Error
from app.core.logger import get_logger,log_calls
from app.storage.minio_client import minio_client


logger = get_logger(__name__)


@log_calls
async def upload_file(bucket_name: str,object_key: str,
    file_data: bytes,content_type: str):
    try:
        result = await asyncio.to_thread(
            minio_client.put_object,
            bucket_name,
            object_key,
            io.BytesIO(file_data),
            len(file_data),
            content_type=content_type
        )

        logger.info(
            "File uploaded successfully | bucket=%s | object_key=%s | size=%s | content_type=%s",
            bucket_name,
            object_key,
            len(file_data),
            content_type
        )

        return result

    except S3Error:
        logger.exception(
            "File upload failed | bucket=%s | object_key=%s",
            bucket_name,
            object_key
        )
        raise


@log_calls
async def download_file(bucket_name: str,object_key: str) -> bytes:
    def _download():
        response = minio_client.get_object(bucket_name, object_key)

        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    try:
        file_data = await asyncio.to_thread(_download)

        logger.info(
            "File downloaded successfully | bucket=%s | object_key=%s | size=%s",
            bucket_name,
            object_key,
            len(file_data)
        )

        return file_data

    except S3Error:
        logger.exception(
            "File download failed | bucket=%s | object_key=%s",
            bucket_name,
            object_key
        )
        raise


@log_calls
async def delete_file(bucket_name: str,object_key: str):
    try:
        await asyncio.to_thread(
            minio_client.remove_object,
            bucket_name,
            object_key
        )

        logger.info(
            "File deleted successfully | bucket=%s | object_key=%s",
            bucket_name,
            object_key
        )

    except S3Error:
        logger.exception(
            "File deletion failed | bucket=%s | object_key=%s",
            bucket_name,
            object_key
        )
        raise


@log_calls
async def get_file_info(bucket_name: str,object_key: str):
    try:
        file_info = await asyncio.to_thread(
            minio_client.stat_object,
            bucket_name,
            object_key
        )

        logger.info(
            "File metadata retrieved successfully | bucket=%s | object_key=%s",
            bucket_name,
            object_key
        )

        return file_info

    except S3Error:
        logger.exception(
            "Failed to retrieve file metadata | bucket=%s | object_key=%s",
            bucket_name,
            object_key
        )
        raise