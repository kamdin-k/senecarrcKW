import asyncio
from contextlib import asynccontextmanager

import sentry_sdk
from fastapi import FastAPI
from fastapi.routing import APIRoute
from starlette.middleware.cors import CORSMiddleware

from app.api.main import api_router
from app.core.config import settings
from app.core.redis import create_redis_client, redis_listener_task, set_redis_client

CHANNEL = "pings:events"
STATE_HASH = "pings:state"



def custom_generate_unique_id(route: APIRoute) -> str:
    return f"{route.tags[0]}-{route.name}"


if settings.SENTRY_DSN and settings.ENVIRONMENT != "local":
    sentry_sdk.init(dsn=str(settings.SENTRY_DSN), enable_tracing=True)


def get_lifespan_or_none() -> None:
    return lifespan if settings.REDIS_URL is not None else None

@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup
    client = create_redis_client()
    set_redis_client(client)

    # ensure connectivity (simple ping loop)
    deadline = asyncio.get_event_loop().time() + 30.0
    last_exc = None
    while asyncio.get_event_loop().time() < deadline:
        try:
            await client.ping()
            break
        except Exception as exc:
            last_exc = exc
            await asyncio.sleep(0.5)
    else:
        raise RuntimeError("Redis not reachable during startup") from last_exc

    stop_event = asyncio.Event()
    listener_task = asyncio.create_task(redis_listener_task(stop_event))

    yield

    # shutdown
    stop_event.set()
    try:
        await listener_task
    except Exception:
        listener_task.cancel()
    try:
        await client.close()
    except Exception:
        pass


app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    generate_unique_id_function=custom_generate_unique_id,
    lifespan=get_lifespan_or_none(),
)


# Set all CORS enabled origins
if settings.all_cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.all_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.include_router(api_router, prefix=settings.API_V1_STR)
