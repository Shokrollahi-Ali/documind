import logging
from typing import Annotated, cast

from fastapi import Depends, HTTPException, Request, status
from langchain_core.embeddings import Embeddings
from langchain_openai import ChatOpenAI
from limits.aio.strategies import SlidingWindowCounterRateLimiter
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from documind.auth.sessions import get_session_user
from documind.core.config import Settings
from documind.core.rate_limiting import RateLimitExceededError, enforce_rate_limit
from documind.db.session import get_database_session
from documind.models.user import User

logger = logging.getLogger(__name__)


async def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


async def get_rate_limiter(request: Request) -> SlidingWindowCounterRateLimiter:
    return cast(SlidingWindowCounterRateLimiter, request.app.state.rate_limiter)


async def enforce_api_rate_limit(
    rate_limiter: SlidingWindowCounterRateLimiter,
    rate_limit: str,
    scope: str,
    identifier: str,
) -> None:
    try:
        await enforce_rate_limit(rate_limiter, rate_limit, scope, identifier)
    except RateLimitExceededError as error:
        logger.warning("Rate limit exceeded: scope=%s", scope)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please try again later.",
            headers={"Retry-After": str(error.retry_after_seconds)},
        ) from error


async def get_embeddings(request: Request) -> Embeddings:
    embeddings = cast(Embeddings | None, request.app.state.embeddings)

    if embeddings is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Document search is unavailable",
        )

    return embeddings


async def get_answer_model(request: Request) -> ChatOpenAI:
    model = cast(ChatOpenAI | None, request.app.state.answer_model)

    if model is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Document answer generation is unavailable",
        )

    return model


async def get_current_user(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    database_session: Annotated[AsyncSession, Depends(get_database_session)],
) -> User:
    session_token = request.cookies.get(settings.session_cookie_name)

    if not session_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    try:
        async with database_session.begin():
            user = await get_session_user(
                database_session=database_session,
                session_token=session_token,
            )
    except SQLAlchemyError as error:
        logger.error("Authentication database failure: %s", type(error).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is temporarily unavailable",
        ) from error

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    return user


async def limit_questions(
    user: Annotated[User, Depends(get_current_user)],
    rate_limiter: Annotated[SlidingWindowCounterRateLimiter, Depends(get_rate_limiter)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    await enforce_api_rate_limit(
        rate_limiter, settings.question_rate_limit, "questions", str(user.id)
    )


async def limit_uploads(
    user: Annotated[User, Depends(get_current_user)],
    rate_limiter: Annotated[SlidingWindowCounterRateLimiter, Depends(get_rate_limiter)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    await enforce_api_rate_limit(rate_limiter, settings.upload_rate_limit, "uploads", str(user.id))
