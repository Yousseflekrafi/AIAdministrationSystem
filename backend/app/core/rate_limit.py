"""Redis fixed-window rate limiting.

Fails open when Redis is unreachable (logged), so a cache outage does not lock every
user out of the platform. Limits are configured in Settings.
"""

from redis.exceptions import RedisError

from app.core.exceptions import RateLimitedError, ServiceUnavailableError
from app.core.logging import get_logger
from app.core.redis import get_redis

logger = get_logger(__name__)


async def enforce_rate_limit(
    bucket: str, key: str, limit: int, window_seconds: int, *, fail_closed: bool = False
) -> None:
    """``fail_closed``: refuse when Redis is down (for costly calls such as AI)."""
    if limit <= 0:
        return
    redis_key = f"rl:{bucket}:{key}"
    try:
        redis = get_redis()
        async with redis.pipeline(transaction=True) as pipe:
            pipe.incr(redis_key)
            pipe.expire(redis_key, window_seconds, nx=True)
            pipe.ttl(redis_key)
            count, _, ttl = await pipe.execute()
    except RedisError as exc:
        logger.warning("rate_limit_unavailable", bucket=bucket, error=type(exc).__name__)
        if fail_closed:
            raise ServiceUnavailableError("Please try again in a moment.") from exc
        return
    if int(count) > limit:
        logger.info("rate_limit_hit", bucket=bucket)
        retry_after = max(int(ttl), 1)
        raise RateLimitedError(headers={"Retry-After": str(retry_after)})
