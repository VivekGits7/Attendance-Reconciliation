from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm

from app.auth.model import User
from app.auth.schemas import AuthResponse, MessageResponse, UserData
from app.auth.service import (
    create_access_token,
    get_current_user,
    oauth2_scheme,
    revoke_access_token,
    verify_password,
)
from app.common import COMMON_ERROR_RESPONSES, UnauthorizedResponse
from app.error import AppException, DatabaseException, UnauthorizedException
from app.limiter import limiter
from app.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def user_data(user: User) -> UserData:
    return UserData.model_validate(user.to_public_dict())


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Log in",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": AuthResponse, "description": "Login successful"},
        401: {"model": UnauthorizedResponse, "description": "Email or password is incorrect"},
    },
)
@limiter.limit("10/minute")
async def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
) -> AuthResponse:
    """
    Authenticate with the Swagger OAuth2 form and return an access token.

    - **username**: account email, required
    - **password**: account password, required
    - admin accounts are added with the admin scripts, there is no signup or password reset API
    """
    try:
        user = await User.find_by_email(form_data.username)
        if (
            not user
            or not user.password_hash
            or not verify_password(form_data.password, str(user.password_hash))
        ):
            raise UnauthorizedException("Invalid email or password")
        if not user.is_active:
            raise UnauthorizedException("User account is inactive")
        return AuthResponse(
            success=True,
            message="Login successful",
            access_token=create_access_token(user),
            token_type="bearer",
            user=user_data(user),
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Login failed: %s", error)
        raise DatabaseException() from error


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Log out",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": MessageResponse, "description": "Token revoked successfully"},
    },
)
@limiter.limit("30/minute")
async def logout(
    request: Request,
    token: str = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    """
    Revoke the current JWT so it cannot be reused.

    - requires a valid bearer token
    """
    try:
        await revoke_access_token(token)
        return MessageResponse(success=True, message="Logged out successfully")
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Logout failed for user %s: %s", current_user.user_id, error)
        raise DatabaseException() from error
