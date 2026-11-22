from datetime import datetime, timezone
from typing import Literal, Optional

from bson import ObjectId
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator
from pymongo import ReturnDocument

from .mongo_db import handle_mongo_errors, matches

router = APIRouter(prefix="/mongo", tags=["MongoDB"])

Status = Literal["scheduled", "live", "finished"]


class ClubRef(BaseModel):
    name: str = Field(min_length=1)
    short_name: str = Field(min_length=3, max_length=3)


class Goal(BaseModel):
    scorer: str = Field(min_length=1)
    club: str = Field(min_length=1)  # the scorer's club
    minute: int = Field(ge=1, le=130)
    own_goal: bool = False


class MatchCreate(BaseModel):
    home_club: ClubRef
    away_club: ClubRef
    kickoff: datetime
    status: Status = "scheduled"
    goals: list[Goal] = []

    @model_validator(mode="after")
    def check_clubs(self):
        if self.home_club.name == self.away_club.name:
            raise ValueError("home and away club must differ")
        names = {self.home_club.name, self.away_club.name}
        for goal in self.goals:
            if goal.club not in names:
                raise ValueError(f"goal club '{goal.club}' is not playing in this match")
        return self


class MatchUpdate(BaseModel):
    kickoff: Optional[datetime] = None
    status: Optional[Status] = None


def parse_id(match_id: str) -> ObjectId:
    if not ObjectId.is_valid(match_id):
        raise HTTPException(status_code=400, detail="Invalid match id")
    return ObjectId(match_id)


def to_api(doc: dict) -> dict:
    """Rename _id to id and derive the score (never stored)."""
    out = dict(doc)
    out["id"] = str(out.pop("_id"))
    home, away = out["home_club"]["name"], out["away_club"]["name"]
    home_score = away_score = 0
    for goal in out["goals"]:
        scored_for_home = (goal["club"] == home) != goal.get("own_goal", False)
        if goal["club"] in (home, away):
            if scored_for_home:
                home_score += 1
            else:
                away_score += 1
    out["home_score"], out["away_score"] = home_score, away_score
    return out


@router.post("/matches", status_code=201)
def create_match(body: MatchCreate):
    now = datetime.now(timezone.utc)
    doc = {**body.model_dump(), "created_at": now, "updated_at": now}
    with handle_mongo_errors():
        result = matches.insert_one(doc)
        return to_api(matches.find_one({"_id": result.inserted_id}))


@router.get("/matches")
def list_matches():
    with handle_mongo_errors():
        return [to_api(d) for d in matches.find().sort("kickoff", -1)]


@router.get("/matches/{match_id}")
def get_match(match_id: str):
    oid = parse_id(match_id)
    with handle_mongo_errors():
        # One query returns the match, both clubs and every goal: no joins.
        doc = matches.find_one({"_id": oid})
    if doc is None:
        raise HTTPException(status_code=404, detail="Match not found")
    return to_api(doc)


@router.patch("/matches/{match_id}")
def update_match(match_id: str, body: MatchUpdate):
    oid = parse_id(match_id)
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="Nothing to update")
    changes["updated_at"] = datetime.now(timezone.utc)
    with handle_mongo_errors():
        doc = matches.find_one_and_update(
            {"_id": oid}, {"$set": changes}, return_document=ReturnDocument.AFTER
        )
    if doc is None:
        raise HTTPException(status_code=404, detail="Match not found")
    return to_api(doc)


@router.post("/matches/{match_id}/goals", status_code=201)
def add_goal(match_id: str, goal: Goal):
    """Atomic update: $push appends to the embedded goals array in one operation."""
    oid = parse_id(match_id)
    with handle_mongo_errors():
        result = matches.update_one(
            {
                "_id": oid,
                # Only accept a goal for one of the two clubs in this match.
                "$or": [{"home_club.name": goal.club}, {"away_club.name": goal.club}],
            },
            {
                "$push": {"goals": goal.model_dump()},
                "$set": {"updated_at": datetime.now(timezone.utc)},
            },
        )
        if result.matched_count == 0:
            if matches.count_documents({"_id": oid}, limit=1) == 0:
                raise HTTPException(status_code=404, detail="Match not found")
            raise HTTPException(
                status_code=400, detail=f"Club '{goal.club}' is not playing in this match"
            )
        return to_api(matches.find_one({"_id": oid}))


@router.delete("/matches/{match_id}")
def delete_match(match_id: str):
    oid = parse_id(match_id)
    with handle_mongo_errors():
        result = matches.delete_one({"_id": oid})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Match not found")
    return {"deleted": match_id}
