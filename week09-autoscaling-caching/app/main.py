"""FastAPI service: Cache-Aside with an external Redis, plus a CPU-bound endpoint."""
import asyncio
import hashlib
import json
import logging
import os
import socket
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

import redis.asyncio as redis
from fastapi import FastAPI, Request, Response
from redis.exceptions import RedisError

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
CACHE_TTL = int(os.getenv("CACHE_TTL", "60"))
SLOW_QUERY_SECONDS = float(os.getenv("SLOW_QUERY_SECONDS", "0.5"))
COMPUTE_ITERATIONS = int(os.getenv("COMPUTE_ITERATIONS", "200000"))
POD_NAME = socket.gethostname()

log = logging.getLogger("uvicorn.error")
# A small dedicated pool keeps CPU work off the event loop, so /health can answer.
cpu_pool = ThreadPoolExecutor(max_workers=2)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # One shared pool per process. When it is full, callers wait briefly.
    pool = redis.BlockingConnectionPool.from_url(
        REDIS_URL,
        max_connections=20,
        timeout=0.2,
        socket_timeout=0.2,
        socket_connect_timeout=0.2,
        decode_responses=True,
    )
    app.state.redis = redis.Redis(connection_pool=pool)
    yield
    await app.state.redis.aclose()
    await pool.disconnect()


app = FastAPI(title="Caching and auto-scaling demo", lifespan=lifespan)


async def slow_query(item_id: int) -> dict:
    """Stands in for an expensive database query."""
    await asyncio.sleep(SLOW_QUERY_SECONDS)
    return {"id": item_id, "name": f"Item {item_id}"}


@app.get("/api/data/{item_id}")
async def get_data(item_id: int, request: Request, response: Response):
    cache = request.app.state.redis
    key = f"data:{item_id}"
    response.headers["X-Pod"] = POD_NAME

    cache_up = True
    try:
        cached = await cache.get(key)
        if cached is not None:
            response.headers["X-Cache"] = "HIT"
            return json.loads(cached)
    except (RedisError, OSError) as exc:
        cache_up = False
        log.warning("Redis read failed: %s", exc)

    data = await slow_query(item_id)

    if cache_up:
        try:
            await cache.set(key, json.dumps(data), ex=CACHE_TTL)
        except (RedisError, OSError) as exc:
            cache_up = False
            log.warning("Redis write failed: %s", exc)

    # BYPASS means Redis was unavailable, so nothing was cached.
    response.headers["X-Cache"] = "MISS" if cache_up else "BYPASS"
    return data


def burn_cpu() -> str:
    # pbkdf2_hmac releases the GIL while it works.
    return hashlib.pbkdf2_hmac("sha256", b"load", b"salt", COMPUTE_ITERATIONS).hex()


@app.get("/api/compute")
async def compute(response: Response):
    digest = await asyncio.get_running_loop().run_in_executor(cpu_pool, burn_cpu)
    response.headers["X-Pod"] = POD_NAME
    return {"result": digest[:16]}


@app.get("/health")
async def health():
    # Does not check Redis: a cache outage must not restart the app pods.
    return {"status": "ok"}
