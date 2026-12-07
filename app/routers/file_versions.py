from uuid import UUID
from fastapi import APIRouter,status,Depends,Query,File,UploadFile
from app.core.dependencies import user_dependency,db_dependency
from app.schemas.file_versions import FileVersionListResponse,FileVersionResponse,FileVersionCompareResponse
from app.services.file_versions_service import (
    get_file_versions_service,create_file_version_service,
    download_file_version_service,compare_file_versions_service
)


from app.schemas.error import ErrorResponse
from app.limiter.rate_limiter import RedisRateLimiter

router = APIRouter(
    prefix="/files"
)

@router.get("/{file_id}/versions",response_model=FileVersionListResponse,
    responses={
        401: {"model": ErrorResponse,"description": "Not authenticated"},
        404: {"model": ErrorResponse,"description": "File not found"},
        422: {"model": ErrorResponse,"description": "Invalid request parameters"}})
async def get_file_versions(file_id: UUID,user: user_dependency,db: db_dependency,
    page: int = Query(1, ge=1),page_size: int = Query(10, ge=1, le=100)):
    return await get_file_versions_service(file_id,user,db,page,page_size)

@router.post("/{file_id}/versions",response_model=FileVersionResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        404: {"model": ErrorResponse, "description": "File not found"},
        413: {"model": ErrorResponse, "description": "File size exceeds the allowed limit"},
        415: {"model": ErrorResponse, "description": "Unsupported file type"},
        429: {"model": ErrorResponse, "description": "Too many file upload requests"},
        503: {"model": ErrorResponse, "description": "Rate limiting service unavailable"}},
    dependencies=[Depends(RedisRateLimiter(limit=5, window=60, key_prefix="file_version_upload"))])
async def create_file_version(file_id: UUID,user: user_dependency,
    db: db_dependency,file: UploadFile = File(...)):
    return await create_file_version_service(file_id,file,user,db)

@router.get("/{file_id}/versions/{version_id}/download",
    responses={
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        404: {"model": ErrorResponse, "description": "File or version not found"},
        429: {"model": ErrorResponse, "description": "Too many download requests"},
        503: {"model": ErrorResponse, "description": "File storage or rate limiting service unavailable"}},
    dependencies=[Depends(RedisRateLimiter(limit=10, window=60, key_prefix="file_version_download"))])
async def download_file_version(file_id: UUID,user: user_dependency,
    db: db_dependency,version_id: UUID):
    return await download_file_version_service(file_id,version_id,user,db)

@router.get("/{file_id}/versions/compare",response_model=FileVersionCompareResponse,
    responses={
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        404: {"model": ErrorResponse, "description": "File or version not found"},
        422: {"model": ErrorResponse, "description": "Invalid request parameters"}})
async def compare_file_versions(file_id: UUID,user: user_dependency,db: db_dependency,
    version_a: int = Query(..., ge=1),version_b: int = Query(..., ge=1)):
    return await compare_file_versions_service(file_id,user,db,version_a,version_b)