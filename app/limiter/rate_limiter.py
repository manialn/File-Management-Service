from fastapi import HTTPException,Request,status
from redis.exceptions import RedisError
from app.core.redis import get_rate_limiter


class RedisRateLimiter:
    def __init__(
        self,
        limit: int,
        window: int,
        key_prefix: str,
    ):
        if limit < 1 or window < 1:
            raise ValueError("limit and window must be positive")

        self.limit = limit
        self.window = window
        self.key_prefix = key_prefix

    async def __call__(self, request: Request):
        redis = get_rate_limiter()

        client_ip = request.client.host if request.client else "unknown"

        key = f"rate_limit:{self.key_prefix}:{client_ip}"

        script = """
        local current = redis.call("INCR", KEYS[1])

        if current == 1 then
            redis.call("EXPIRE", KEYS[1], ARGV[1])
        end

        local ttl = redis.call("TTL", KEYS[1])

        return {current, ttl}
        """

        try:
            current, ttl = await redis.eval(
                script,
                1,
                key,
                self.window,
            )
        except RedisError:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Rate limiting service is temporarily unavailable.")

        if current > self.limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Try again later.",
                headers={"Retry-After": str(max(ttl, 0))})