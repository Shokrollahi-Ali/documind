import hashlib
import logging
import math
import time

from limits import RateLimitItem, parse_many
from limits.aio.strategies import SlidingWindowCounterRateLimiter
from limits.errors import StorageError
from limits.storage import storage_from_string

from documind.core.config import Settings

logger = logging.getLogger(__name__)


class RateLimitExceededError(Exception):
    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__("Rate limit exceeded")
        self.retry_after_seconds = retry_after_seconds


def create_email_identifier(email: str) -> str:
    normalized_email = email.strip().lower()
    return hashlib.sha256(normalized_email.encode()).hexdigest()


def create_rate_limiter(settings: Settings) -> SlidingWindowCounterRateLimiter:
    storage_url = settings.rate_limit_storage_url.get_secret_value()
    storage = storage_from_string(f"async+{storage_url}", wrap_exceptions=True)
    return SlidingWindowCounterRateLimiter(storage)


def seconds_until(reset_time: float) -> int:
    return max(1, math.ceil(reset_time - time.time()))


async def enforce_limit(
    rate_limiter: SlidingWindowCounterRateLimiter,
    limit: RateLimitItem,
    scope: str,
    identifier: str,
) -> None:
    if await rate_limiter.hit(limit, scope, identifier):
        return

    window = await rate_limiter.get_window_stats(limit, scope, identifier)
    raise RateLimitExceededError(retry_after_seconds=seconds_until(window.reset_time))


async def enforce_rate_limit(
    rate_limiter: SlidingWindowCounterRateLimiter,
    rate_limit: str,
    scope: str,
    identifier: str,
) -> None:
    try:
        for limit in parse_many(rate_limit):
            await enforce_limit(rate_limiter, limit, scope, identifier)
    except StorageError:
        logger.exception("Rate limit storage is unavailable: scope=%s", scope)
