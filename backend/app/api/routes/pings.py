import json

from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

from app.api.deps import CurrentUser, SyncRedisClient
from app.core.broadcast import broadcaster

router = APIRouter(
    prefix="", tags=["ping"]
)  # prefix kept empty so paths are /ws/pings and /api/v1/state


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
def get_state(
    current_user: CurrentUser,
    sync_redis_client: SyncRedisClient,
    page: int = Query(1, ge=1),
    size: int = Query(100, ge=1, le=1000),
):
    """
    Offset pagination backed by a Redis sorted set index "pings:index".
    Assumes your writer does:
      HSET pings:state <addr> <json>
      ZADD pings:index <timestamp> <addr>
    """

    if not current_user.is_superuser:
        raise HTTPException(status_code=401, detail="Not enough permissions")

    start = (page - 1) * size
    stop = start + size - 1

    # Get keys in descending score (most recent first). Use ZREVRANGE.
    addrs: list[str] = sync_redis_client.zrevrange("pings:index", start, stop)
    if not addrs:
        return JSONResponse({"page": page, "size": size, "total": 0, "items": []})

    # Fetch the state for all addresses in a pipeline (HMGET alternative: multiple HGET)
    pipe = sync_redis_client.pipeline()
    for a in addrs:
        pipe.hget("pings:state", a)
    raws = pipe.execute()

    items = []
    for raw in raws:
        if raw is None:
            continue
        try:
            items.append(json.loads(raw))
        except Exception:
            # skip / or include raw string based on preference
            items.append({"raw": raw})
    # Optionally return totals (costly: ZCARD is O(1) but still an extra call)
    total = sync_redis_client.zcard("pings:index")
    return JSONResponse({"page": page, "size": size, "total": total, "items": items})


@router.get("/state_scan")
def get_state_scan(
    current_user: CurrentUser,
    sync_redis_client: SyncRedisClient,
    cursor: int = Query(0, ge=0),
    count: int = Query(100, ge=1, le=1000),
):
    """
    Cursor-based, HSCAN-driven pagination. Unordered and eventually-consistent.
    Returns: {"cursor": <next>, "items": [...]}
    """
    if not current_user.is_superuser:
        raise HTTPException(status_code=401, detail="Not enough permissions")

    # HSCAN returns (new_cursor, dict_of_kvs) in many clients
    new_cursor, raw_map = sync_redis_client.hscan("pings:state", cursor=cursor, count=count)
    items = []
    for k, v in raw_map.items():
        try:
            items.append(json.loads(v))
        except Exception:
            items.append({"addr": k, "raw": v})
    return JSONResponse({"cursor": int(new_cursor), "items": items})
