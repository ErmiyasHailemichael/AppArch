"""API tests for the PostgreSQL side. Requires `docker compose up -d` first."""

import psycopg
from fastapi.testclient import TestClient

from app.config import POSTGRES_DSN
from app.main import app

client = TestClient(app)
MISSING_ID = 999_999_999


def two_clubs():
    clubs = client.get("/sql/clubs").json()
    return clubs[0]["id"], clubs[1]["id"]


def new_match():
    home, away = two_clubs()
    response = client.post(
        "/sql/matches",
        json={"home_club_id": home, "away_club_id": away, "kickoff": "2026-12-01T15:00:00Z"},
    )
    assert response.status_code == 201
    return response.json()


def test_create_read_update_delete_match_and_cascade():
    match = new_match()
    match_id = match["id"]
    assert match["status"] == "scheduled"

    player_id = client.get("/sql/players").json()[0]["id"]
    goal = client.post(
        "/sql/goals", json={"match_id": match_id, "player_id": player_id, "minute": 10}
    )
    assert goal.status_code == 201

    read = client.get(f"/sql/matches/{match_id}")
    assert read.status_code == 200
    assert len(read.json()["goals"]) == 1  # joined from the goals table

    update = client.patch(f"/sql/matches/{match_id}", json={"status": "finished"})
    assert update.status_code == 200
    assert client.get(f"/sql/matches/{match_id}").json()["status"] == "finished"

    assert client.delete(f"/sql/matches/{match_id}").status_code == 200
    assert client.get(f"/sql/matches/{match_id}").status_code == 404

    # ON DELETE CASCADE: the goal must be gone too.
    with psycopg.connect(POSTGRES_DSN) as conn:
        count = conn.execute("SELECT COUNT(*) FROM goals WHERE match_id = %s", (match_id,)).fetchone()[0]
    assert count == 0


def test_goal_with_invalid_match_id_is_rejected():
    player_id = client.get("/sql/players").json()[0]["id"]
    response = client.post(
        "/sql/goals", json={"match_id": MISSING_ID, "player_id": player_id, "minute": 10}
    )
    assert response.status_code == 400
    assert "fk_goals_match" in response.json()["detail"]


def test_match_with_same_home_and_away_club_is_rejected():
    home, _ = two_clubs()
    response = client.post(
        "/sql/matches",
        json={"home_club_id": home, "away_club_id": home, "kickoff": "2026-12-01T15:00:00Z"},
    )
    assert response.status_code == 400
    assert "chk_different_clubs" in response.json()["detail"]


def test_deleting_a_club_with_matches_is_blocked():
    home, _ = two_clubs()
    response = client.delete(f"/sql/clubs/{home}")
    assert response.status_code == 400


def test_invalid_input_returns_400():
    match = new_match()
    player_id = client.get("/sql/players").json()[0]["id"]
    response = client.post(
        "/sql/goals", json={"match_id": match["id"], "player_id": player_id, "minute": 0}
    )
    assert response.status_code == 400
    client.delete(f"/sql/matches/{match['id']}")


def test_unknown_match_returns_404():
    assert client.get(f"/sql/matches/{MISSING_ID}").status_code == 404
    assert client.delete(f"/sql/matches/{MISSING_ID}").status_code == 404
