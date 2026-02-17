import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

from app.core.broadcast import broadcaster
from app.core.redis import get_redis_client

router = APIRouter(prefix="", tags=["ping"])  # prefix kept empty so paths are /ws/pings and /api/v1/state


@router.websocket("/ws/pings")
async def ws_pings(ws: WebSocket):
    """
    WebSocket endpoint for live ping events. Clients should send some text
    periodically to avoid connection being considered idle (or rely on server pings).
    """
    await broadcaster.connect(ws)
    try:
        while True:
            # we don't expect meaningful client messages; keepalive from client is ok
            await ws.receive_text()
    except WebSocketDisconnect:
        broadcaster.disconnect(ws)


@router.get("/state")
async def get_state():
    """
    Return the current pings state stored in Redis (IP -> JSON).
    This endpoint will be available at /api/v1/state (because router is included under api_router).
    """
    redis = get_redis_client()
    raw: dict[str, str] = await redis.hgetall("pings:state")
    parsed = {k: json.loads(v) for k, v in raw.items()}
    return JSONResponse(parsed)
