from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .sql_db import execute

router = APIRouter(prefix="/sql", tags=["PostgreSQL"])

Status = Literal["scheduled", "live", "finished"]


class MatchCreate(BaseModel):
    home_club_id: int
    away_club_id: int
    kickoff: datetime
    status: Status = "scheduled"


class MatchUpdate(BaseModel):
    kickoff: Optional[datetime] = None
    status: Optional[Status] = None


class GoalCreate(BaseModel):
    match_id: int
    player_id: int
    minute: int = Field(ge=1, le=130)
    own_goal: bool = False


# Score is derived from goals (never stored). A goal counts for the scorer's club,
# or for the opponent when it is an own goal.
MATCH_SELECT = """
SELECT m.id, m.kickoff, m.status, m.created_at, m.updated_at,
       m.home_club_id, hc.name AS home_club,
       m.away_club_id, ac.name AS away_club,
       (SELECT COUNT(*) FROM goals g JOIN players p ON p.id = g.player_id
         WHERE g.match_id = m.id
           AND ((p.club_id = m.home_club_id AND NOT g.own_goal)
             OR (p.club_id = m.away_club_id AND g.own_goal))) AS home_score,
       (SELECT COUNT(*) FROM goals g JOIN players p ON p.id = g.player_id
         WHERE g.match_id = m.id
           AND ((p.club_id = m.away_club_id AND NOT g.own_goal)
             OR (p.club_id = m.home_club_id AND g.own_goal))) AS away_score
FROM matches m
JOIN clubs hc ON hc.id = m.home_club_id
JOIN clubs ac ON ac.id = m.away_club_id
"""

GOALS_SELECT = """
SELECT g.id, g.minute, g.own_goal, p.id AS player_id, p.name AS scorer, c.name AS club
FROM goals g
JOIN players p ON p.id = g.player_id
JOIN clubs c ON c.id = p.club_id
WHERE g.match_id = %s
ORDER BY g.minute, g.id
"""


def load_match(match_id: int) -> dict:
    match = execute(MATCH_SELECT + " WHERE m.id = %s", (match_id,), fetch="one")
    if match is None:
        raise HTTPException(status_code=404, detail="Match not found")
    match["goals"] = execute(GOALS_SELECT, (match_id,), fetch="all")
    return match


@router.get("/clubs")
def list_clubs():
    return execute("SELECT id, name, short_name FROM clubs ORDER BY name", fetch="all")


@router.get("/players")
def list_players():
    return execute(
        "SELECT p.id, p.name, p.position, p.shirt_number, p.club_id, c.name AS club "
        "FROM players p JOIN clubs c ON c.id = p.club_id ORDER BY c.name, p.name",
        fetch="all",
    )


@router.delete("/clubs/{club_id}")
def delete_club(club_id: int):
    # ON DELETE RESTRICT: the database refuses if the club still has players or matches.
    row = execute("DELETE FROM clubs WHERE id = %s RETURNING id", (club_id,), fetch="one")
    if row is None:
        raise HTTPException(status_code=404, detail="Club not found")
    return {"deleted": club_id}


@router.post("/matches", status_code=201)
def create_match(body: MatchCreate):
    row = execute(
        "INSERT INTO matches (home_club_id, away_club_id, kickoff, status) "
        "VALUES (%s, %s, %s, %s) RETURNING id",
        (body.home_club_id, body.away_club_id, body.kickoff, body.status),
        fetch="one",
    )
    return load_match(row["id"])


@router.get("/matches")
def list_matches():
    return execute(MATCH_SELECT + " ORDER BY m.kickoff DESC, m.id DESC", fetch="all")


@router.get("/matches/{match_id}")
def get_match(match_id: int):
    return load_match(match_id)


@router.patch("/matches/{match_id}")
def update_match(match_id: int, body: MatchUpdate):
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="Nothing to update")
    # Column names come from the model's own field names, never from the client.
    assignments = ", ".join(f"{column} = %s" for column in changes)
    row = execute(
        f"UPDATE matches SET {assignments} WHERE id = %s RETURNING id",
        (*changes.values(), match_id),
        fetch="one",
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Match not found")
    return load_match(match_id)


@router.delete("/matches/{match_id}")
def delete_match(match_id: int):
    # ON DELETE CASCADE removes the match's goals in the same statement.
    row = execute("DELETE FROM matches WHERE id = %s RETURNING id", (match_id,), fetch="one")
    if row is None:
        raise HTTPException(status_code=404, detail="Match not found")
    return {"deleted": match_id}


@router.post("/goals", status_code=201)
def create_goal(body: GoalCreate):
    # An unknown match_id or player_id is rejected by the foreign keys, not by Python.
    return execute(
        "INSERT INTO goals (match_id, player_id, minute, own_goal) "
        "VALUES (%s, %s, %s, %s) RETURNING id, match_id, player_id, minute, own_goal",
        (body.match_id, body.player_id, body.minute, body.own_goal),
        fetch="one",
    )
