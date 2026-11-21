import pytest
from unittest.mock import AsyncMock,MagicMock,patch
from fastapi import HTTPException, Request, status
from redis.exceptions import RedisError

from app.limiter.rate_limiter import RedisRateLimiter


# ---------- Initialization ----------

@pytest.mark.parametrize(
    "limit,window",
    [
        (0, 60),
        (5, 0),
        (-1, 60),
        (5, -1),
    ],
)
def test_invalid_rate_limiter_configuration(limit, window):
    with pytest.raises(ValueError):
        RedisRateLimiter(
            limit=limit,
            window=window,
            key_prefix="test",
        )


# ---------- Request Handling ----------

def create_request(client_ip="127.0.0.1"):
    request = MagicMock(spec=Request)
    request.client.host = client_ip
    return request


@pytest.mark.asyncio
async def test_request_within_rate_limit():
    limiter = RedisRateLimiter(limit=5, window=60, key_prefix="test")
    mock_redis = MagicMock()
    mock_redis.eval = AsyncMock(return_value=[3, 45])

    with patch(
        "app.limiter.rate_limiter.get_rate_limiter",
        return_value=mock_redis,
    ):
        await limiter(create_request())

    mock_redis.eval.assert_awaited_once()

    assert mock_redis.eval.await_args.args[2] == "rate_limit:test:127.0.0.1"
    assert mock_redis.eval.await_args.args[3] == 60


@pytest.mark.asyncio
async def test_request_exceeding_rate_limit():
    limiter = RedisRateLimiter(limit=5, window=60, key_prefix="test")
    mock_redis = MagicMock()
    mock_redis.eval = AsyncMock(return_value=[6, 40])

    with patch(
        "app.limiter.rate_limiter.get_rate_limiter",
        return_value=mock_redis,
    ):
        with pytest.raises(HTTPException) as exc_info:
            await limiter(create_request())

    assert exc_info.value.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert exc_info.value.headers["Retry-After"] == "40"


@pytest.mark.asyncio
async def test_retry_after_is_not_negative():
    limiter = RedisRateLimiter(limit=5, window=60, key_prefix="test")
    mock_redis = MagicMock()
    mock_redis.eval = AsyncMock(return_value=[6, -1])

    with patch(
        "app.limiter.rate_limiter.get_rate_limiter",
        return_value=mock_redis,
    ):
        with pytest.raises(HTTPException) as exc_info:
            await limiter(create_request())

    assert exc_info.value.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert exc_info.value.headers["Retry-After"] == "0"


@pytest.mark.asyncio
async def test_redis_error_returns_503():
    limiter = RedisRateLimiter(limit=5, window=60, key_prefix="test")
    mock_redis = MagicMock()
    mock_redis.eval = AsyncMock(side_effect=RedisError("Redis unavailable"))

    with patch(
        "app.limiter.rate_limiter.get_rate_limiter",
        return_value=mock_redis,
    ):
        with pytest.raises(HTTPException) as exc_info:
            await limiter(create_request())

    assert exc_info.value.status_code == status.HTTP_503_SERVICE_UNAVAILABLE


@pytest.mark.asyncio
async def test_different_ips_use_different_keys():
    limiter = RedisRateLimiter(limit=5, window=60, key_prefix="test")
    mock_redis = MagicMock()
    mock_redis.eval = AsyncMock(return_value=[1, 60])

    with patch(
        "app.limiter.rate_limiter.get_rate_limiter",
        return_value=mock_redis,
    ):
        await limiter(create_request("127.0.0.1"))
        await limiter(create_request("192.168.1.10"))

    calls = mock_redis.eval.await_args_list

    assert calls[0].args[2] == "rate_limit:test:127.0.0.1"
    assert calls[1].args[2] == "rate_limit:test:192.168.1.10"


@pytest.mark.asyncio
async def test_missing_client_uses_unknown_ip():
    limiter = RedisRateLimiter(limit=5, window=60, key_prefix="test")
    mock_redis = MagicMock()
    mock_redis.eval = AsyncMock(return_value=[1, 60])

    request = MagicMock(spec=Request)
    request.client = None

    with patch(
        "app.limiter.rate_limiter.get_rate_limiter",
        return_value=mock_redis,
    ):
        await limiter(request)

    assert mock_redis.eval.await_args.args[2] == "rate_limit:test:unknown"
