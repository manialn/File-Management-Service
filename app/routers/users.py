from fastapi import APIRouter,status,Depends
from app.core.dependencies import db_dependency,user_dependency
from app.schemas.users import UserResponse,ChangePasswordRequest
from app.services.users_service import (
    get_me_service,change_password_service,delete_user_service
)
from app.schemas.error import ErrorResponse
from app.limiter.rate_limiter import RedisRateLimiter

router = APIRouter(
    prefix="/users"
)

@router.get("/me", status_code=status.HTTP_200_OK, response_model=UserResponse,
    responses={401: {"model": ErrorResponse, "description": "Not authenticated"}})
async def get_me(user: user_dependency):
    return await get_me_service(user)

@router.patch("/me/password",status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse, "description": "Current password is incorrect or new password is the same as current password"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        429: {"model": ErrorResponse, "description": "Too many password change requests"},
        503: {"model": ErrorResponse, "description": "Rate limiting service unavailable"},},
    dependencies=[Depends(RedisRateLimiter(limit=5, window=60, key_prefix="change_password"))])
async def change_password(request:ChangePasswordRequest,user: user_dependency,db: db_dependency):
    return await change_password_service(user,request.current_password,
        request.new_password,db)

@router.delete("/me", status_code=status.HTTP_200_OK,
    responses={401: {"model": ErrorResponse, "description": "Not authenticated"},})
async def delete_user(user: user_dependency,db: db_dependency):
    return await delete_user_service(user,db)