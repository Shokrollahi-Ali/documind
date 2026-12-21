import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from limits.aio.strategies import SlidingWindowCounterRateLimiter
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from documind.api.dependencies import (
    enforce_api_rate_limit,
    get_current_user,
    get_rate_limiter,
    get_settings,
)
from documind.api.routes import CURRENT_USER, LOGIN, LOGOUT, REGISTER
from documind.auth.login import InvalidCredentialsError, login_user
from documind.auth.registration import EmailAlreadyRegisteredError, register_user
from documind.auth.sessions import delete_auth_session
from documind.core.config import Settings
from documind.core.rate_limiting import create_email_identifier
from documind.db.session import get_database_session
from documind.models.user import User
from documind.schemas.auth import LoginRequest, RegisterRequest, UserResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["auth"])


@router.post(
    REGISTER,
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    registration: RegisterRequest,
    database_session: Annotated[AsyncSession, Depends(get_database_session)],
) -> UserResponse:
    try:
        user = await register_user(
            database_session=database_session,
            registration=registration,
        )
    except EmailAlreadyRegisteredError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from error
    except SQLAlchemyError as error:
        logger.error("Registration database failure: %s", type(error).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Registration is temporarily unavailable",
        ) from error

    return UserResponse.model_validate(user)


@router.post(LOGIN, response_model=UserResponse)
async def login(
    credentials: LoginRequest,
    response: Response,
    database_session: Annotated[AsyncSession, Depends(get_database_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    rate_limiter: Annotated[SlidingWindowCounterRateLimiter, Depends(get_rate_limiter)],
) -> UserResponse:
    await enforce_api_rate_limit(
        rate_limiter,
        settings.login_rate_limit,
        "login",
        create_email_identifier(credentials.email),
    )

    try:
        result = await login_user(
            database_session=database_session,
            credentials=credentials,
            session_lifetime_seconds=settings.session_lifetime_seconds,
        )
    except InvalidCredentialsError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        ) from error
    except SQLAlchemyError as error:
        logger.error("Login database failure: %s", type(error).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Login is temporarily unavailable",
        ) from error

    user_response = UserResponse.model_validate(result.user)

    response.set_cookie(
        key=settings.session_cookie_name,
        value=result.session_token,
        max_age=settings.session_lifetime_seconds,
        httponly=True,
        secure=settings.environment == "production",
        samesite="lax",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"

    return user_response


@router.get(CURRENT_USER, response_model=UserResponse)
async def current_user(
    response: Response,
    user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    response.headers["Cache-Control"] = "no-store"
    return UserResponse.model_validate(user)


@router.post(
    LOGOUT,
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def logout(
    request: Request,
    database_session: Annotated[AsyncSession, Depends(get_database_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    session_token = request.cookies.get(settings.session_cookie_name)

    if session_token:
        try:
            await delete_auth_session(
                database_session=database_session,
                session_token=session_token,
            )
        except SQLAlchemyError as error:
            logger.error("Logout database failure: %s", type(error).__name__)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Logout is temporarily unavailable",
            ) from error

    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        secure=settings.environment == "production",
        httponly=True,
        samesite="lax",
    )
    response.headers["Cache-Control"] = "no-store"

    return response
