# app/core/redis.py
import os

import redis.asyncio as aioredis

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")

_redis: aioredis.Redis | None = None


def create_redis_client() -> aioredis.Redis:
    """Create a new redis client (do not call at import time)."""
    return aioredis.from_url(REDIS_URL, decode_responses=True)


def set_redis_client(client: aioredis.Redis) -> None:
    global _redis
    _redis = client


def get_redis_client() -> aioredis.Redis:
    if _redis is None:
        raise RuntimeError("Redis client not initialized (call set_redis_client during startup).")
    return _redis
