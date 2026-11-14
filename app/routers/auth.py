from app.core.dependencies import db_dependency,form_data
from fastapi import APIRouter,status,Depends
from app.schemas.auth import 
from app.services.auth_service import register_user,login_user,refresh_access_token,logout_user
from app.schemas.error import ErrorResponse
from app.limiter.rate_limiter import RedisRateLimiter


router = APIRouter(
    prefix="/auth"
)