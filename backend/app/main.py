import asyncio
import json
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
import sentry_sdk
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.middleware.cors import CORSMiddleware

from app.api.main import api_router
from app.core.config import settings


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
        for ws in self.connections:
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

redis = aioredis.from_url("redis://redis:6379", decode_responses=True)
CHANNEL = "pings:events"
STATE_HASH = "pings:state"


b = Broadcaster()

async def redis_listener():
    pubsub = redis.pubsub()
    await pubsub.subscribe(CHANNEL)
    async for item in pubsub.listen():
        if item is None:
            continue
        if item.get("type") != "message":
            continue
        data = item.get("data")
        # broadcast to websockets
        await b.broadcast(data)


@asynccontextmanager
async def lifespan(app: FastAPI):
    asyncio.create_task(redis_listener())
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    generate_unique_id_function=custom_generate_unique_id,
    lifespan=lifespan,
)

@app.get("/state")
async def get_state():
    data = await redis.hgetall(STATE_HASH)
    # data is map addr->json string
    parsed = {k: json.loads(v) for k, v in data.items()}
    return JSONResponse(parsed)

@app.websocket("/ws/pings")
async def websocket_endpoint(ws: WebSocket):
    await b.connect(ws)
    try:
        while True:
            # We don't expect messages from client; keep alive
            await ws.receive_text()
    except WebSocketDisconnect:
        b.disconnect(ws)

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
