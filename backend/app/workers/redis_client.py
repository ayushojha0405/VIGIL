"""Redis client construction and connectivity health check helpers."""

from __future__ import annotations

from typing import Any

import redis


def create_redis_client(
    redis_url: str,
    *,
    decode_responses: bool = True,
    socket_connect_timeout: float = 2.0,
    socket_timeout: float = 2.0,
) -> redis.Redis[Any]:
    """Create a Redis client configured with deterministic socket timeouts."""
    return redis.Redis.from_url(
        redis_url,
        decode_responses=decode_responses,
        socket_connect_timeout=socket_connect_timeout,
        socket_timeout=socket_timeout,
    )


def check_redis_health(
    redis_url: str,
    *,
    client: redis.Redis[Any] | None = None,
) -> tuple[bool, str | None]:
    """Ping Redis and return connectivity status plus optional error summary."""
    owned_client = client is None
    active_client = client or create_redis_client(redis_url)
    try:
        pong = active_client.ping()
        return (bool(pong), None if pong else "Redis PING returned falsy response")
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"
    finally:
        if owned_client:
            try:
                active_client.close()
            except Exception:
                pass
