import redis
import redis.asyncio as aioredis

from app.core.config import settings


class RedisManager:
    _sync_client: redis.Redis | None = None
    _async_client: redis.Redis | None = None

    @classmethod
    def _create_sync_client(cls) -> redis.Redis:
        """Create (but do not set) a sync Redis client instance."""
        return redis.from_url(settings.REDIS_URL, decode_responses=True)

    @classmethod
    def _create_async_client(cls) -> aioredis.Redis:
        """Create (but do not set) an async Redis client instance."""
        return aioredis.from_url(settings.REDIS_URL, decode_responses=True)

    @classmethod
    def init_sync_client(cls) -> redis.Redis:
        """Initialize and store the sync client (idempotent)."""
        if cls._sync_client is None:
            cls._sync_client = cls._create_sync_client()
        return cls._sync_client

    @classmethod
    def init_async_client(cls) -> aioredis.Redis:
        """Initialize and store the async client (idempotent)."""
        if cls._async_client is None:
            cls._async_client = cls._create_async_client()
        return cls._async_client

    @classmethod
    def get_sync_client(cls) -> redis.Redis | None:
        return cls._sync_client

    @classmethod
    def get_async_client(cls) -> aioredis.Redis | None:
        return cls._async_client

    @classmethod
    async def close_async_client(cls) -> None:
        if cls._async_client is not None:
            try:
                await cls._async_client.close()
            finally:
                cls._async_client = None

    @classmethod
    def close_sync_client(cls) -> None:
        if cls._sync_client is not None:
            try:
                cls._sync_client.close()
            finally:
                cls._sync_client = None

    @classmethod
    async def shutdown(cls) -> None:
        """Convenience: close both clients (awaitable)."""
        await cls.close_async_client()
        # sync close can be called in event loop's default executor if needed
        cls.close_sync_client()
