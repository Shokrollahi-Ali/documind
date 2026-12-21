import asyncio
import logging
from unittest.mock import AsyncMock

import pytest
from limits.aio.strategies import SlidingWindowCounterRateLimiter
from limits.errors import StorageError

from documind.core.config import Settings
from documind.core.rate_limiting import (
    RateLimitExceededError,
    create_email_identifier,
    create_rate_limiter,
    enforce_rate_limit,
)


def create_test_rate_limiter() -> SlidingWindowCounterRateLimiter:
    return create_rate_limiter(Settings(_env_file=None))


async def send_requests(
    rate_limiter: SlidingWindowCounterRateLimiter,
    rate_limit: str,
    identifier: str,
    count: int,
) -> None:
    for _ in range(count):
        await enforce_rate_limit(rate_limiter, rate_limit, "questions", identifier)


def test_allows_requests_within_the_limit() -> None:
    rate_limiter = create_test_rate_limiter()

    asyncio.run(send_requests(rate_limiter, "3/minute", "user-1", count=3))


def test_rejects_the_request_after_the_limit() -> None:
    rate_limiter = create_test_rate_limiter()

    with pytest.raises(RateLimitExceededError) as error:
        asyncio.run(send_requests(rate_limiter, "3/minute", "user-1", count=4))

    assert 1 <= error.value.retry_after_seconds <= 60


def test_counts_each_user_separately() -> None:
    rate_limiter = create_test_rate_limiter()

    async def send_requests_for_two_users() -> None:
        await send_requests(rate_limiter, "2/minute", "user-1", count=2)
        await send_requests(rate_limiter, "2/minute", "user-2", count=2)

    asyncio.run(send_requests_for_two_users())


def test_counts_each_scope_separately() -> None:
    rate_limiter = create_test_rate_limiter()

    async def send_questions_and_uploads() -> None:
        await enforce_rate_limit(rate_limiter, "1/minute", "questions", "user-1")
        await enforce_rate_limit(rate_limiter, "1/minute", "uploads", "user-1")

    asyncio.run(send_questions_and_uploads())


def test_applies_every_limit_in_a_combined_rule() -> None:
    rate_limiter = create_test_rate_limiter()

    with pytest.raises(RateLimitExceededError) as error:
        asyncio.run(send_requests(rate_limiter, "10/minute;2/day", "user-1", count=3))

    assert error.value.retry_after_seconds > 60


def test_allows_requests_when_storage_is_unavailable(caplog: pytest.LogCaptureFixture) -> None:
    rate_limiter = AsyncMock(spec=SlidingWindowCounterRateLimiter)
    rate_limiter.hit.side_effect = StorageError(ConnectionError("Redis unavailable"))

    with caplog.at_level(logging.ERROR, logger="documind.core.rate_limiting"):
        asyncio.run(enforce_rate_limit(rate_limiter, "1/minute", "questions", "user-1"))

    assert "Rate limit storage is unavailable: scope=questions" in caplog.text


def test_email_identifier_ignores_case_and_spaces() -> None:
    assert create_email_identifier(" Alice@Example.com ") == create_email_identifier(
        "alice@example.com"
    )


def test_email_identifier_does_not_contain_the_email() -> None:
    identifier = create_email_identifier("alice@example.com")

    assert "alice" not in identifier
    assert len(identifier) == 64
