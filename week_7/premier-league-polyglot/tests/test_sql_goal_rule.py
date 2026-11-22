"""A goal's player must play for one of the two clubs in the match."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def club_id(name):
    return next(c["id"] for c in client.get("/sql/clubs").json() if c["name"] == name)


def player_id(club):
    return next(p["id"] for p in client.get("/sql/players").json() if p["club"] == club)


def test_goal_by_player_from_outside_the_match_is_rejected():
    match = client.post(
        "/sql/matches",
        json={
            "home_club_id": club_id("Arsenal"),
            "away_club_id": club_id("Chelsea"),
            "kickoff": "2026-12-05T15:00:00Z",
        },
    ).json()

    outsider = client.post(
        "/sql/goals",
        json={"match_id": match["id"], "player_id": player_id("Liverpool"), "minute": 30},
    )
    assert outsider.status_code == 400
    assert "trg_goal_player_in_match" in outsider.json()["detail"]

    insider = client.post(
        "/sql/goals",
        json={"match_id": match["id"], "player_id": player_id("Arsenal"), "minute": 30},
    )
    assert insider.status_code == 201

    client.delete(f"/sql/matches/{match['id']}")
