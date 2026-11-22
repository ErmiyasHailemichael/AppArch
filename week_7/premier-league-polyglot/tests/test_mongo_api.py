"""API tests for the MongoDB side. Requires `docker compose up -d` first."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
MISSING_OID = "0" * 24

PAYLOAD = {
    "home_club": {"name": "Arsenal", "short_name": "ARS"},
    "away_club": {"name": "Chelsea", "short_name": "CHE"},
    "kickoff": "2026-12-01T15:00:00Z",
    "goals": [{"scorer": "Bukayo Saka", "club": "Arsenal", "minute": 23}],
}


def test_create_read_update_push_delete():
    created = client.post("/mongo/matches", json=PAYLOAD)
    assert created.status_code == 201
    match_id = created.json()["id"]
    assert created.json()["home_score"] == 1

    # One read returns the whole match, goals included.
    read = client.get(f"/mongo/matches/{match_id}")
    assert read.status_code == 200
    assert len(read.json()["goals"]) == 1

    # Atomic update: push a sub-item into the embedded array.
    pushed = client.post(
        f"/mongo/matches/{match_id}/goals",
        json={"scorer": "Cole Palmer", "club": "Chelsea", "minute": 41},
    )
    assert pushed.status_code == 201
    assert len(pushed.json()["goals"]) == 2
    assert pushed.json()["away_score"] == 1

    updated = client.patch(f"/mongo/matches/{match_id}", json={"status": "finished"})
    assert updated.status_code == 200
    assert updated.json()["status"] == "finished"

    assert client.delete(f"/mongo/matches/{match_id}").status_code == 200
    assert client.get(f"/mongo/matches/{match_id}").status_code == 404


def test_invalid_id_returns_400():
    assert client.get("/mongo/matches/not-an-id").status_code == 400


def test_unknown_match_returns_404():
    assert client.get(f"/mongo/matches/{MISSING_OID}").status_code == 404
    assert client.delete(f"/mongo/matches/{MISSING_OID}").status_code == 404


def test_goal_for_club_not_in_match_returns_400():
    created = client.post("/mongo/matches", json=PAYLOAD)
    match_id = created.json()["id"]
    response = client.post(
        f"/mongo/matches/{match_id}/goals",
        json={"scorer": "Mohamed Salah", "club": "Liverpool", "minute": 12},
    )
    assert response.status_code == 400
    client.delete(f"/mongo/matches/{match_id}")


def test_same_home_and_away_club_returns_400():
    bad = {**PAYLOAD, "away_club": PAYLOAD["home_club"]}
    assert client.post("/mongo/matches", json=bad).status_code == 400
