"""Worker service (consumer): processes orders from RabbitMQ with explicit ACK/NACK."""
import json
import logging
import random
import time

import pika.exceptions

import common

logging.basicConfig(level=logging.INFO, format="%(asctime)s [worker] %(message)s")
logging.getLogger("pika").setLevel(logging.WARNING)
log = logging.getLogger("worker")


def handle_message(channel, method, properties, body):
    tag = method.delivery_tag

    # 1. Malformed message ("poison pill"): reject WITHOUT requeue -> dead-letter queue.
    try:
        message = json.loads(body)
        job_id = message["job_id"]
        payload = message["payload"]
    except (ValueError, KeyError, TypeError):
        log.error("malformed message, sending to DLQ: %r", body[:200])
        channel.basic_nack(delivery_tag=tag, requeue=False)
        return

    # 2. Idempotency: a redelivered message for finished work is just acknowledged.
    order = common.get_order(job_id)
    if order is not None and order["status"] == "completed":
        log.info("duplicate delivery job=%s already completed, ACK", job_id)
        channel.basic_ack(delivery_tag=tag)
        return

    try:
        log.info("consumed job=%s (redelivered=%s)", job_id, method.redelivered)
        common.set_status(job_id, "processing")

        time.sleep(random.uniform(3, 5))  # simulated fulfillment work
        if payload.get("simulate_failure"):
            raise RuntimeError("simulated processing failure")

        common.set_status(job_id, "completed")
        channel.basic_ack(delivery_tag=tag)  # ACK only after success
        log.info("ACK job=%s completed", job_id)
    except Exception as exc:  # noqa: BLE001
        if method.redelivered:
            # Already retried once: give up and dead-letter it.
            common.set_status(job_id, "failed", str(exc))
            channel.basic_nack(delivery_tag=tag, requeue=False)
            log.error("NACK (to DLQ) job=%s: %s", job_id, exc)
        else:
            # First failure: treat as transient and requeue for one retry.
            common.set_status(job_id, "queued", f"retrying: {exc}")
            channel.basic_nack(delivery_tag=tag, requeue=True)
            log.warning("NACK (requeue) job=%s: %s", job_id, exc)


def run():
    common.init_db()
    while True:
        try:
            connection, channel = common.open_channel()
            channel.basic_qos(prefetch_count=1)  # one in-flight message per worker
            channel.basic_consume(
                queue=common.QUEUE,
                on_message_callback=handle_message,
                auto_ack=False,  # explicit acknowledgments
            )
            log.info("waiting for messages on '%s' (Ctrl+C to stop)", common.QUEUE)
            channel.start_consuming()
        except pika.exceptions.AMQPConnectionError:
            log.warning("broker not reachable, retrying in 3s")
            time.sleep(3)
        except KeyboardInterrupt:
            log.info("stopping")
            break


if __name__ == "__main__":
    run()
