import redis.asyncio as redis
from app.core.config import settings


cache_client: redis.Redis | None = None
rate_limit_client: redis.Redis | None = None


async def init_redis() -> None:
    global cache_client, rate_limit_client

    if cache_client is None:
        cache_client = redis.from_url(
            settings.REDIS_URL,
            db=settings.REDIS_CACHE_DB,
            decode_responses=True,
            health_check_interval=30,
        )

    if rate_limit_client is None:
        rate_limit_client = redis.from_url(
            settings.REDIS_URL,
            db=settings.REDIS_RATE_LIMIT_DB,
            decode_responses=True,
            health_check_interval=30,
        )

    await cache_client.ping()
    await rate_limit_client.ping()


async def close_redis() -> None:
    global cache_client, rate_limit_client

    if cache_client is not None:
        await cache_client.aclose()
        cache_client = None

    if rate_limit_client is not None:
        await rate_limit_client.aclose()
        rate_limit_client = None


def get_cache() -> redis.Redis:
    if cache_client is None:
        raise RuntimeError("Redis cache client is not initialized.")

    return cache_client


def get_rate_limiter() -> redis.Redis:
    if rate_limit_client is None:
        raise RuntimeError("Redis rate limit client is not initialized.")

    return rate_limit_client