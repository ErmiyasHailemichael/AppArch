"""Thin PostgreSQL helper. Every statement is parameterized (%s placeholders),
so user input is never concatenated into SQL."""

import logging

import psycopg
from fastapi import HTTPException
from psycopg.rows import dict_row

from .config import POSTGRES_DSN

log = logging.getLogger(__name__)


def execute(query: str, params: tuple = (), *, fetch: str = "none"):
    """Run ONE statement in its own transaction.

    fetch: "one" -> a dict or None, "all" -> list of dicts, "none" -> row count.
    Constraint violations become HTTP 400; connection problems 503; anything
    else 500 without leaking internals.
    """
    try:
        with psycopg.connect(POSTGRES_DSN, row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                if fetch == "one":
                    return cur.fetchone()
                if fetch == "all":
                    return cur.fetchall()
                return cur.rowcount
    except (psycopg.IntegrityError, psycopg.DataError) as exc:
        detail = exc.diag.constraint_name or exc.diag.message_primary or "invalid data"
        raise HTTPException(status_code=400, detail=f"Constraint violation: {detail}")
    except psycopg.OperationalError:
        log.exception("PostgreSQL unavailable")
        raise HTTPException(status_code=503, detail="Database unavailable")
    except psycopg.Error:
        log.exception("PostgreSQL error")
        raise HTTPException(status_code=500, detail="Database error")
