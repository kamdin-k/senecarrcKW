# app/main.py
import asyncio
import json
from contextlib import asynccontextmanager

import sentry_sdk
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.middleware.cors import CORSMiddleware

from app.api.main import api_router
from app.core.config import settings
from app.core.redis import create_redis_client, get_redis_client, set_redis_client

CHANNEL = "pings:events"
STATE_HASH = "pings:state"


class Broadcaster:
    def __init__(self):
        self.connections: set[WebSocket] = set()

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.connections.add(ws)

    def disconnect(self, ws: WebSocket):
        self.connections.discard(ws)

    async def broadcast(self, msg: str):
        to_remove = []
        for ws in list(self.connections):
            try:
                await ws.send_text(msg)
            except Exception:
                to_remove.append(ws)
        for ws in to_remove:
            self.disconnect(ws)


b = Broadcaster()


def custom_generate_unique_id(route: APIRoute) -> str:
    return f"{route.tags[0]}-{route.name}"


if settings.SENTRY_DSN and settings.ENVIRONMENT != "local":
    sentry_sdk.init(dsn=str(settings.SENTRY_DSN), enable_tracing=True)


async def redis_listener_task(stop_event: asyncio.Event):
    """
    Background task: subscribe to CHANNEL and forward messages to connected websockets.
    Stops when stop_event is set.
    """
    redis = get_redis_client()
    pubsub = redis.pubsub()
    await pubsub.subscribe(CHANNEL)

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
            await pubsub.unsubscribe(CHANNEL)
            await pubsub.close()
        except Exception:
            pass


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
    lifespan=lifespan,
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
