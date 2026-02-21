import asyncio

import redis.asyncio as aioredis

from app.core.broadcast import broadcaster as b
from app.core.config import settings

_redis: aioredis.Redis | None = None


def create_redis_client() -> aioredis.Redis:
    """Create a new redis client (do not call at import time)."""
    return aioredis.from_url(settings.REDIS_URL, decode_responses=True)


def set_redis_client(client: aioredis.Redis) -> None:
    global _redis
    _redis = client


def get_redis_client() -> aioredis.Redis:
    if _redis is None:
        raise RuntimeError("Redis client not initialized (call set_redis_client during startup).")
    return _redis


async def redis_listener_task(stop_event: asyncio.Event):
    """
    Background task: subscribe to CHANNEL and forward messages to connected websockets.
    Stops when stop_event is set.
    """
    redis = get_redis_client()
    pubsub = redis.pubsub()
    await pubsub.subscribe(settings.REDIS_CHANNEL)

    try:
        while not stop_event.is_set():
            item = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            # get_message returns None when timed out
            if not item:
                await asyncio.sleep(0)  # cooperative scheduling
                continue
            # item is dict-like with 'type' and 'data'
            data = item.get("data")
            if data is None:
                continue
            # broadcast the message to websockets
            await b.broadcast(data)
    finally:
        try:
            await pubsub.unsubscribe(settings.REDIS_CHANNEL)
            await pubsub.close()
        except Exception:
            pass


