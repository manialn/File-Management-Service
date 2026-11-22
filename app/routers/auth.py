from fastapi import APIRouter,status,Depends
from app.core.dependencies import db_dependency,form_data
from app.schemas.auth import (
    RegisterRequest,RegisterResponse,TokenResponse,RefreshTokenRequest,
    VerifyEmailRequest,EmailRequest,ResetPasswordRequest
)
from app.services.auth_service import (
    register_service,login_service,refresh_service,logout_service,
    verify_email_service,resend_verification_service,
    forgot_password_service,reset_password_service
)
from app.schemas.error import ErrorResponse
from app.limiter.rate_limiter import RedisRateLimiter


router = APIRouter(
    prefix="/auth"
)

@router.post("/register",status_code=status.HTTP_201_CREATED,response_model=RegisterResponse,
    responses={
        400: {"model": ErrorResponse, "description": "Email already exists"},
        429: {"model": ErrorResponse, "description": "Too many registration requests"}, 
        503: {"model": ErrorResponse, "description": "Rate limiting service unavailable"}},
    dependencies=[Depends(RedisRateLimiter(limit=5, window=60, key_prefix="register"))])
async def register(request: RegisterRequest,db: db_dependency,):
    return await register_service(request.email,request.password,db=db)


@router.post("/login",status_code=status.HTTP_200_OK,response_model=TokenResponse,
    responses={
        401: {"model": ErrorResponse, "description": "Invalid credentials"},
        403: {"model": ErrorResponse, "description": "Account is inactive or email is not verified"},
        429: {"model": ErrorResponse, "description": "Too many login requests"}, 
        503: {"model": ErrorResponse, "description": "Rate limiting service unavailable"}},
    dependencies=[Depends(RedisRateLimiter(limit=5, window=60, key_prefix="login"))])
async def login(request: form_data,db: db_dependency):
    return await login_service(request,db)


@router.post('/refresh',status_code=status.HTTP_200_OK,response_model=TokenResponse,
    responses={
        401: {"model": ErrorResponse,"description": "Invalid, expired, revoked, or otherwise unusable refresh token"},
        403: {"model": ErrorResponse,"description": "Account is inactive or email is not verified"},
        404: {"model": ErrorResponse,"description": "User not found"},
        429: {"model": ErrorResponse,"description": "Too many refresh requests"},
        503: {"model": ErrorResponse,"description": "Rate limiting service unavailable"},
    },
    dependencies=[Depends(RedisRateLimiter(limit=10, window=60, key_prefix="refresh"))])
async def refresh(request: RefreshTokenRequest,db: db_dependency):
    return await refresh_service(request.refresh_token,db)

@router.post("/logout",status_code=status.HTTP_200_OK,
    responses={
        401: {"model": ErrorResponse,"description": "Invalid, expired, or already revoked refresh token",}
    },)
async def logout(request: RefreshTokenRequest,db: db_dependency):
    return await logout_service(request.refresh_token,db)

#email
@router.post("/verify-email",status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse,"description": "Invalid, expired, or already used verification token"},
        429: {"model": ErrorResponse,"description": "Too many verification attempts"},
        503: {"model": ErrorResponse,"description": "Rate limiting service unavailable"},
    },
    dependencies=[Depends(RedisRateLimiter(limit=5, window=60, key_prefix="verify_email"))])
async def verify_email(request: VerifyEmailRequest,db: db_dependency):
    return await verify_email_service(request.token,db)

@router.post("/resend-verification",status_code=status.HTTP_200_OK,
    responses={
        429: {"model": ErrorResponse, "description": "Too many resend requests"},
        503: {"model": ErrorResponse, "description": "Rate limiting service unavailable"}},
    dependencies=[Depends(RedisRateLimiter(limit=5, window=60, key_prefix="resend_verification"))])
async def resend_verification(request: EmailRequest,db: db_dependency):
    return await resend_verification_service(request.email,db)

@router.post("/forgot-password",status_code=status.HTTP_200_OK,
    responses={
        429: {"model": ErrorResponse, "description": "Too many password reset requests"},
        503: {"model": ErrorResponse, "description": "Rate limiting service unavailable"},
    },
    dependencies=[Depends(RedisRateLimiter(limit=5, window=60, key_prefix="forgot_password"))])
async def forgot_password(request: EmailRequest,db: db_dependency):
    return await forgot_password_service(request.email,db=db)

@router.post("/reset-password",status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse, "description": "Invalid, expired, or already used reset token"},
        429: {"model": ErrorResponse, "description": "Too many password reset requests"},
        503: {"model": ErrorResponse, "description": "Rate limiting service unavailable"},
    },
    dependencies=[Depends(RedisRateLimiter(limit=5, window=60, key_prefix="reset_password"))])
async def reset_password(request: ResetPasswordRequest,db: db_dependency):
    return await reset_password_service(request.token,request.new_password,db=db)


