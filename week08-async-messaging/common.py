"""Shared config, RabbitMQ helpers and the SQLite status store."""
import json
import os
import sqlite3
import time
from contextlib import contextmanager
import threading
import pika

RABBIT_URL = os.getenv("RABBIT_URL", "amqp://guest:guest@localhost:5672/%2F")
QUEUE = "orders"
DLQ = "orders.dlq"
DB_PATH = os.getenv("DB_PATH", "orders.db")


# ---------- RabbitMQ ----------
def declare_topology(channel):
    """Durable main queue plus a dead-letter queue for poison messages."""
    channel.queue_declare(queue=DLQ, durable=True)
    channel.queue_declare(
        queue=QUEUE,
        durable=True,
        arguments={
            "x-dead-letter-exchange": "",          # default exchange
            "x-dead-letter-routing-key": DLQ,      # rejected msgs land here
        },
    )


def open_channel():
    connection = pika.BlockingConnection(pika.URLParameters(RABBIT_URL))
    channel = connection.channel()
    declare_topology(channel)
    return connection, channel

_publisher_lock = threading.Lock()
_publisher_conn = None
_publisher_chan = None


def _publisher_channel():
    """Reuse one connection/channel. pika's BlockingConnection is not
    thread-safe, so callers must hold _publisher_lock."""
    global _publisher_conn, _publisher_chan
    if _publisher_conn is None or _publisher_conn.is_closed or _publisher_chan.is_closed:
        _publisher_conn, _publisher_chan = open_channel()
        _publisher_chan.confirm_delivery()
    return _publisher_chan


def warm_up() -> None:
    with _publisher_lock:
        _publisher_channel()


def publish_order(job_id: str, payload: dict) -> None:
    """Publish a persistent message on the shared channel and wait for the broker's confirm."""
    global _publisher_conn, _publisher_chan
    body = json.dumps({"job_id": job_id, "payload": payload})
    properties = pika.BasicProperties(
        delivery_mode=pika.DeliveryMode.Persistent,
        content_type="application/json",
        message_id=job_id,
    )
    with _publisher_lock:
        for attempt in (1, 2):
            try:
                _publisher_channel().basic_publish(
                    exchange="", routing_key=QUEUE, body=body,
                    properties=properties, mandatory=True,
                )
                return
            except (pika.exceptions.AMQPError, OSError):
                # Stale connection (e.g. broker restarted): drop it, retry once.
                try:
                    if _publisher_conn is not None and _publisher_conn.is_open:
                        _publisher_conn.close()
                except Exception:
                    pass
                _publisher_conn = _publisher_chan = None
                if attempt == 2:
                    raise


# ---------- SQLite status store ----------
@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")  # API and worker are separate processes
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with db() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS orders (
                   id         TEXT PRIMARY KEY,
                   payload    TEXT NOT NULL,
                   status     TEXT NOT NULL,
                   error      TEXT,
                   created_at REAL NOT NULL,
                   updated_at REAL NOT NULL
               )"""
        )


def create_order(job_id: str, payload: dict) -> None:
    now = time.time()
    with db() as conn:
        conn.execute(
            "INSERT INTO orders (id, payload, status, created_at, updated_at) "
            "VALUES (?, ?, 'queued', ?, ?)",
            (job_id, json.dumps(payload), now, now),
        )


def set_status(job_id: str, status: str, error: str | None = None) -> None:
    with db() as conn:
        conn.execute(
            "UPDATE orders SET status = ?, error = ?, updated_at = ? WHERE id = ?",
            (status, error, time.time(), job_id),
        )


def get_order(job_id: str):
    with db() as conn:
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (job_id,)).fetchone()
    return dict(row) if row else None
