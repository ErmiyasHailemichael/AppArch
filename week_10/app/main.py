import asyncio
import json
import logging
import os
import random
import sys
import time
import traceback
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

# ---------- Structured JSON logging ----------
class JsonFormatter(logging.Formatter):
    def format(self, record):
        entry = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
        }
        entry.update(getattr(record, "fields", {}))
        if record.exc_info:
            entry["stack_trace"] = "".join(traceback.format_exception(*record.exc_info))
        return json.dumps(entry)

handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(JsonFormatter())
logger = logging.getLogger("app")
logger.setLevel(logging.INFO)
logger.addHandler(handler)
logger.propagate = False

# ---------- Prometheus metrics ----------
REQUESTS = Counter("http_requests_total", "Total HTTP requests", ["method", "route", "status_code"])
DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "route"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)
IN_PROGRESS = Gauge("http_requests_in_progress", "Requests currently being processed")

ERROR_RATE = float(os.getenv("ERROR_RATE", "0.5"))

app = FastAPI(title="Observability Lab")


@app.middleware("http")
async def observe(request: Request, call_next):
    if request.url.path == "/metrics":  # do not log or count Prometheus scrapes
        return await call_next(request)
    correlation_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    start = time.perf_counter()
    IN_PROGRESS.inc()
    status = 500
    response = None
    exc_info = None
    try:
        response = await call_next(request)
        status = response.status_code
    except Exception:
        exc_info = sys.exc_info()
        response = JSONResponse({"detail": "Internal Server Error"}, status_code=500)
    finally:
        IN_PROGRESS.dec()

    duration = time.perf_counter() - start
    route_obj = request.scope.get("route")
    route = route_obj.path if route_obj else "unmatched"  # template, never the raw URL
    REQUESTS.labels(request.method, route, str(status)).inc()
    DURATION.labels(request.method, route).observe(duration)

    fields = {
        "method": request.method,
        "path": request.url.path,
        "route": route,
        "status_code": status,
        "duration_ms": round(duration * 1000, 2),
        "correlationId": correlation_id,
    }
    level = logging.ERROR if status >= 500 else logging.INFO
    logger.log(level, "request completed", extra={"fields": fields}, exc_info=exc_info)
    response.headers["X-Request-ID"] = correlation_id
    return response


@app.get("/api/fast")
async def fast():
    return {"status": "ok"}


@app.get("/api/slow")
async def slow():
    await asyncio.sleep(0.8)
    return {"status": "ok", "delay_ms": 800}


@app.get("/api/error")
async def error():
    if random.random() < ERROR_RATE:
        raise RuntimeError("simulated failure in /api/error")
    return {"status": "ok"}


@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
