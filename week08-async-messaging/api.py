"""Ingress REST API (producer): accepts orders, enqueues them, returns 202."""
import logging
import uuid
from pathlib import Path

import pika.exceptions
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import common

logging.basicConfig(level=logging.INFO, format="%(asctime)s [api] %(message)s")
logging.getLogger("pika").setLevel(logging.WARNING)
log = logging.getLogger("api")

common.init_db()
try:
    common.warm_up()
except Exception:
    pass  # broker not up yet; the first request will connect instead
app = FastAPI(title="Order Ingress API")


class OrderIn(BaseModel):
    customer_name: str = Field(min_length=1, max_length=100)
    item: str = Field(min_length=1, max_length=100)
    quantity: int = Field(ge=1, le=100)
    # Demo only: makes the worker raise, to exercise NACK / dead-letter handling.
    simulate_failure: bool = False


# Plain `def` so FastAPI runs the blocking pika/SQLite calls in a thread pool
# instead of blocking the event loop.
@app.post("/api/orders", status_code=202)
def create_order(order: OrderIn):
    job_id = str(uuid.uuid4())
    payload = order.model_dump()
    common.create_order(job_id, payload)  # status = queued
    try:
        common.publish_order(job_id, payload)
    except (pika.exceptions.AMQPError, OSError) as exc:
        log.error("publish failed job=%s: %s", job_id, exc)
        common.set_status(job_id, "failed", "broker unavailable")
        raise HTTPException(status_code=503, detail="Message broker unavailable")
    log.info("published job=%s", job_id)
    # Return immediately: we never wait for the worker.
    return {"job_id": job_id, "status": "queued"}


@app.get("/api/orders/{job_id}")
def get_order(job_id: str):
    order = common.get_order(job_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return {
        "job_id": order["id"],
        "status": order["status"],
        "error": order["error"],
        "created_at": order["created_at"],
        "updated_at": order["updated_at"],
    }


@app.get("/")
def index():
    return FileResponse(Path(__file__).parent / "static" / "index.html")
