# Asynchronous Integration: REST API and Message Queue Decoupling

A small order-processing service that separates **request ingestion** from **background fulfillment**.
A FastAPI producer accepts orders and returns `202 Accepted` immediately. A separate worker processes
them from a durable RabbitMQ queue, so a slow or crashed worker never blocks the API.

- **Stack:** Python, FastAPI, RabbitMQ (Docker Compose), SQLite (status store), plain HTML/JS front end
- **Workflow:** Order Placement -> Background Fulfillment

## Architecture Topology and Data Flow

```
                 1. POST /api/orders                      2. write status = 'queued'
 Browser / curl ---------------------> FastAPI API ------------------------------+
        ^                               (producer)                                v
        |                                   |                              +--------------+
        | 6. GET /api/orders/{id}           | 3. publish (persistent,      | SQLite       |
        |    (polling, 200 OK)              |    publisher confirm)        | status store |
        |                                   v                              +--------------+
        |                        +----------------------+                    ^        ^
        +------------------------|  RabbitMQ            |                    |        |
           reads status          |  queue: orders       |  4. deliver        |        | 5. status =
                                 |  (durable)           |-----------> Worker +        |   'processing',
                                 +----------+-----------+          (consumer)         |   then 'completed'
                                            |                           |             |
                                            | NACK (requeue=False)      | 5b. ACK only after success
                                            v                           +----> back to RabbitMQ
                                 +----------------------+
                                 |  queue: orders.dlq   |   poison / repeatedly failing messages
                                 +----------------------+
```

| Component | File | Role |
|---|---|---|
| REST producer | `api.py` | Validates input, writes `queued`, publishes a persistent message, returns `202` with a Job ID |
| Message broker | `docker-compose.yml` | RabbitMQ with management UI; durable `orders` queue and `orders.dlq` dead-letter queue |
| Worker consumer | `worker.py` | Manual ACK after success; NACK-requeue once on a transient failure, then dead-letter; skips duplicates |
| Status store | `common.py` | SQLite shared by the API and worker (`queued`, `processing`, `completed`, `failed`) |
| Front end | `static/index.html` | Submit form, "Send 5 orders" burst button, live status polling |

## Prerequisites and Run Guide

Prerequisites: Docker Desktop (running), Python 3.10+.

```bash
# 1. Start the message broker (management UI: http://localhost:15672, guest / guest)
docker compose up -d

# 2. Install dependencies
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 3. Start the API (terminal 1)
uvicorn api:app --port 8000

# 4. Start the worker (terminal 2, same venv)
python worker.py
```

Submit a sample payload and poll for status:

```bash
curl -i -X POST http://localhost:8000/api/orders \
  -H "Content-Type: application/json" \
  -d '{"customer_name":"Ermi","item":"Notebook","quantity":1}'
# -> HTTP/1.1 202 Accepted   {"job_id":"<uuid>","status":"queued"}

curl http://localhost:8000/api/orders/<job_id>
# -> {"job_id":"<uuid>","status":"queued|processing|completed|failed", ...}
```

Or open http://localhost:8000, click **Place order** or **Send 5 orders**, and watch the status badges update.

## AI Disclosure and Prompt Appendix

**AI tool used:** Claude (Anthropic), used to generate the initial draft of the API, worker, Docker Compose file, and front end.

**Exact prompt submitted:**

```
Act as a senior distributed systems architect. Build a decoupled,
event-driven service demonstrating synchronous REST ingestion and
asynchronous message queue processing using Python/FastAPI and RabbitMQ.

Workflow: Order Placement -> Background Fulfillment.

The project must include:

1. Ingress REST API (Producer):
   - POST /api/orders: validates input, generates a unique Job ID,
     pushes the payload onto a durable message queue, and IMMEDIATELY
     returns HTTP 202 Accepted with the Job ID.
   - GET /api/orders/{id}: returns the current job status
     ('queued', 'processing', 'completed', 'failed').

2. Message Broker:
   - RabbitMQ running via Docker Compose (include the management UI).

3. Worker Service (Consumer):
   - Continuously listens on the queue.
   - Simulates work with a 3-5 second processing delay.
   - Updates a shared job status store (SQLite) on completion.
   - Implements explicit message acknowledgments (ACK on success,
     NACK/requeue on transient failure).

4. A lightweight HTML page that submits orders and polls the status live,
   showing 'queued' -> 'processing' -> 'completed'.

Provide the API code, worker code, Docker Compose file, requirements.txt,
and step-by-step setup commands. The API and worker run as separate
local processes so I can stop the worker on its own.
```

### Audit against the Message Architecture checklist

| Check | Result |
|---|---|
| Real broker, not a fake in-memory queue | Pass. RabbitMQ in Docker; messages live in the broker, not in the API process |
| Immediate `202 Accepted` | Pass. The API never waits for the worker |
| ACK only after success (`auto_ack=False`) | Pass. `basic_ack` is called after the status is set to `completed` |
| Durable queue and persistent messages | Pass. `durable=True` on the queues, `delivery_mode=Persistent` on messages |

### What the AI got right
Real external broker, manual acknowledgments, durable queues with persistent messages, publisher confirms,
a dead-letter queue for poison messages, a duplicate-delivery check in the worker, and `202` returned without
awaiting the worker.

### Flaw I caught and fixed: new broker connection on every request
The draft opened a **new RabbitMQ connection, channel, and queue declaration inside every `POST /api/orders`**.
The QA checklist requires a response under 100 ms. Measured from the browser, the draft gave
**106 ms** (first request), then 45, 85, and 49 ms: it worked, but the cost was variable and sometimes over the limit.

**Fix:** a single shared publisher connection and channel, protected by a lock (pika's `BlockingConnection` is not
thread-safe), warmed up when the API starts, with one automatic reconnect-and-retry if the connection has gone stale.
After the fix the same measurement gave **33, 36, and 34 ms**.

### Known limitations (found by reading the code, not fixed)
- If the worker is killed mid-job, the status stays `processing` until the broker redelivers the message to a worker.
- The API writes `queued` to SQLite and then publishes. If the API crashed between the two steps, an order could stay
  `queued` with no message (the dual-write problem). A transactional outbox would fix this.
- The shared publisher connection is not serviced while idle, so after a long idle period the broker may close it.
  The retry logic reconnects, which makes that one request slower.
- SQLite is fine for a single-machine demo but would be replaced by a networked database in production.

## QA Test Summary

| # | Check | Result |
|---|---|---|
| 1 | Asynchronous decoupling | Pass. `POST` returns `202 Accepted` with a unique Job ID in about 33-36 ms. The UI shows `queued`, then `processing`, then `completed` after the 3-5 second simulated work, without blocking |
| 2 | Burst traffic and queue buffering | Pass. Sent 5 orders at once. In the RabbitMQ UI, queued messages peaked at about 4 (3 ready, 1 unacknowledged) while the single worker processed one job at a time, then drained to 0. API stayed responsive |
| 3 | Worker resilience and crash recovery | Pass. Stopped the worker (Consumers: 0), submitted 2 orders: the API still returned `202` and the queue showed Ready: 2. After restarting the worker, both orders were consumed (`redelivered=False`), ACKed, and reached `completed`. No lost data |
| 4 | Console and terminal health | API log shows `202 Accepted` for each `POST` and `200 OK` for each status poll. Worker log shows `consumed` and `ACK` lines for every job. Browser DevTools Network view is shown in the video |

## Trade-offs of Asynchronous Messaging

- **Gained:** burst leveling (the queue absorbs spikes), failure isolation (a crashed worker does not take down ingestion), temporal decoupling.
- **Paid:** eventual consistency (clients must poll for status), at-least-once delivery (consumers must be idempotent), and extra operational pieces (broker, DLQ, monitoring).