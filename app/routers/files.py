from uuid import UUID
from fastapi import APIRouter,status,Depends,UploadFile,File,Query
from typing import Optional
from app.core.dependencies import user_dependency,db_dependency
from app.schemas.files import FileResponse,FileListResponse
from app.services.files_service import (
    upload_file_service,get_files_service,
    download_file_service,delete_file_service
)
from app.schemas.error import ErrorResponse
from app.limiter.rate_limiter import RedisRateLimiter

router = APIRouter(
    prefix="/files"
)

@router.post("/upload",status_code=status.HTTP_201_CREATED,response_model=FileResponse,
    responses={
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        413: {"model": ErrorResponse, "description": "File size exceeds the allowed limit"},
        415: {"model": ErrorResponse, "description": "Unsupported file type"},
        429: {"model": ErrorResponse, "description": "Too many file upload requests"},
        503: {"model": ErrorResponse, "description": "Rate limiting service unavailable"}},
        dependencies=[Depends(RedisRateLimiter(limit=5, window=60, key_prefix="file_upload"))])
async def upload_file(user: user_dependency, db: db_dependency, file: UploadFile = File(...)):
    return await upload_file_service(file,user,db)

@router.get("",response_model=FileListResponse,
    responses={
        401: {"model": ErrorResponse,"description": "Not authenticated"},
        422: {"model": ErrorResponse,"description": "Invalid request parameters"}})
async def get_files(user: user_dependency,db: db_dependency,
    page: int = Query(1, ge=1),page_size: int = Query(10, ge=1, le=100),search: Optional[str] = None):
    return await get_files_service(user,db,page,page_size,search)

@router.get("/{file_id}/download",responses={
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        404: {"model": ErrorResponse, "description": "File not found"},
        429: {"model": ErrorResponse, "description": "Too many download requests"},
        503: {"model": ErrorResponse, "description": "Rate limiting service unavailable"}},
    dependencies=[Depends(RedisRateLimiter(limit=10, window=60, key_prefix="file_download"))])
async def download_file(file_id: UUID,user: user_dependency,db: db_dependency):
    return await download_file_service(file_id,user,db)

@router.delete("/{file_id}", status_code=status.HTTP_204_NO_CONTENT,
    responses={
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        404: {"model": ErrorResponse, "description": "File not found"}})
async def delete_file(file_id: UUID, user: user_dependency, db: db_dependency):
    await delete_file_service(file_id, user, db)