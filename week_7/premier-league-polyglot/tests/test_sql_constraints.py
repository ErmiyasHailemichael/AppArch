"""Talk to PostgreSQL directly (no API) to prove the DATABASE enforces its own rules."""

import psycopg
import pytest

from app.config import POSTGRES_DSN

MISSING_ID = 999_999_999


def seeded_ids(conn):
    match_id = conn.execute("SELECT MIN(id) FROM matches").fetchone()[0]
    player_id = conn.execute("SELECT MIN(id) FROM players").fetchone()[0]
    return match_id, player_id


def test_database_rejects_orphan_goal():
    with psycopg.connect(POSTGRES_DSN) as conn:
        _, player_id = seeded_ids(conn)
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            conn.execute(
                "INSERT INTO goals (match_id, player_id, minute) VALUES (%s, %s, %s)",
                (MISSING_ID, player_id, 10),
            )


def test_database_rejects_minute_outside_1_to_130():
    with psycopg.connect(POSTGRES_DSN) as conn:
        match_id, player_id = seeded_ids(conn)
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                "INSERT INTO goals (match_id, player_id, minute) VALUES (%s, %s, %s)",
                (match_id, player_id, 200),
            )


def test_database_rejects_same_home_and_away_club():
    with psycopg.connect(POSTGRES_DSN) as conn:
        club_id = conn.execute("SELECT MIN(id) FROM clubs").fetchone()[0]
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                "INSERT INTO matches (home_club_id, away_club_id, kickoff) VALUES (%s, %s, now())",
                (club_id, club_id),
            )
