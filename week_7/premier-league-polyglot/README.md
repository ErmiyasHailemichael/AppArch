# Premier League Match Tracker: Polyglot Persistence (PostgreSQL + MongoDB)

The same domain (Clubs, Players, Matches, Goals) modeled in a relational database and in a document database, behind one FastAPI service. `/sql/...` talks to PostgreSQL, `/mongo/...` talks to MongoDB.

> Fixtures, scorelines and player data are made up for testing.

## Domain and schemas

### SQL (PostgreSQL, 3NF): `sql/01_schema.sql`

```
clubs (id PK, name UNIQUE, short_name UNIQUE)
  |1
  |--< players (id PK, club_id FK RESTRICT, name, position CHECK, shirt_number CHECK, UNIQUE(club_id, shirt_number))
  |--< matches (id PK, home_club_id FK RESTRICT, away_club_id FK RESTRICT,
  |             kickoff, status CHECK, CHECK(home_club_id <> away_club_id))
                  |1
                  |--< goals (id PK, match_id FK CASCADE, player_id FK RESTRICT,
                              minute CHECK 1..130, own_goal)
players |1 --< goals
```

- Real `FOREIGN KEY` constraints on every relationship, indexes on every foreign key and on `matches.kickoff`.
- `ON DELETE CASCADE`: deleting a match deletes its goals. `ON DELETE RESTRICT`: a club with players or matches cannot be deleted.
- `CHECK` constraints: home club must differ from away club, goal minute 1 to 130, valid status and position.
- The score is **derived** from the goals table, not stored, so there is no column that can drift out of sync.
- `updated_at` is maintained by a trigger.

### MongoDB: `mongo/init.js`

One document per match. Club names and goals are embedded, so reading a full match is one query with no joins.

```json
{
  "_id": "ObjectId(...)",
  "home_club": { "name": "Arsenal", "short_name": "ARS" },
  "away_club": { "name": "Chelsea", "short_name": "CHE" },
  "kickoff": "2026-08-22T15:00:00Z",
  "status": "finished",
  "goals": [
    { "scorer": "Bukayo Saka",  "club": "Arsenal", "minute": 23, "own_goal": false },
    { "scorer": "Cole Palmer",  "club": "Chelsea", "minute": 41, "own_goal": false },
    { "scorer": "Declan Rice",  "club": "Arsenal", "minute": 78, "own_goal": false }
  ],
  "created_at": "...", "updated_at": "..."
}
```

Indexes: `{kickoff: -1}`, `{status: 1, kickoff: -1}`, `{"goals.scorer": 1}`. A `$jsonSchema` validator on the collection rejects malformed documents.

## Prerequisites and setup

You need Docker and Python 3.11+.

```bash
docker compose up -d                 # PostgreSQL 16 + MongoDB 7, schema and seed data load automatically
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload        # http://localhost:8000/docs
```

Seed scripts only run on the first start. To reset everything: `docker compose down -v && docker compose up -d`.

Connection settings default to the compose file. Override with `POSTGRES_DSN`, `MONGO_URI` and `MONGO_DB`.

## API

| Method | Path | Notes |
|---|---|---|
| POST | `/sql/matches`, `/mongo/matches` | 201 |
| GET | `/sql/matches`, `/mongo/matches` | list, newest first |
| GET | `/sql/matches/{id}`, `/mongo/matches/{id}` | one match with goals and derived score |
| PATCH | `/sql/matches/{id}`, `/mongo/matches/{id}` | update status or kickoff |
| DELETE | `/sql/matches/{id}`, `/mongo/matches/{id}` | cascade (SQL) or document removal (Mongo) |
| POST | `/sql/goals` | goal row; FK rejects an unknown match or player |
| POST | `/mongo/matches/{id}/goals` | atomic `$push` into the embedded array |
| DELETE | `/sql/clubs/{id}` | blocked by `RESTRICT` when the club has players or matches |
| GET | `/sql/clubs`, `/sql/players` | helpers for choosing ids |

Status codes: 201 created, 200 OK, 400 invalid input or constraint violation, 404 not found, 503 database down.

All SQL uses parameterized `%s` placeholders. The only dynamic SQL is the column list of the PATCH statement, which comes from the model's own field names, never from client input.

## Running the tests

```bash
docker compose up -d
pytest -v
```

- `tests/test_sql_api.py`: SQL CRUD, cascade, orphan-goal rejection, restrict on club delete, 400 and 404 handling.
- `tests/test_sql_constraints.py`: talks to PostgreSQL directly to prove the *database* rejects an orphan goal, an out-of-range minute and a match against itself.
- `tests/test_mongo_api.py`: Mongo CRUD, single-read of a full match, atomic `$push`, invalid id, wrong-club goal.

## AI disclosure and prompt appendix

**AI tool used:** Claude (Anthropic).

**Prompt submitted (exact):**

```
Act as a senior database architect. Build a Premier League match tracker (Clubs, Players, Matches, Goals) with polyglot persistence, using the same domain in both engines.

PostgreSQL: 3NF tables with primary keys, real FOREIGN KEYs, timestamps, and indexes on all foreign keys. Deleting a match cascades to its goals; deleting a club with players or matches is blocked. Add CHECK constraints (home club ≠ away club, goal minute 1–130). Give the DDL.

MongoDB: one document per match with goals and club names embedded, so reading a full match is a single query with no joins. Show a sample JSON document and the indexes.

Python/FastAPI CRUD (create, read by ID, list, update, delete) for both databases under /sql and /mongo. Use parameterized queries only. Return 201, 200, 400 and 404 correctly, and handle database errors cleanly.

Also give me docker-compose for both databases, seed data, and tests, including one that proves inserting a goal with an invalid match_id is rejected.

List any assumptions you made.
```

**What the AI got right:**
- Normalized Postgres schema (clubs, players, matches, goals) with foreign keys, named CHECK constraints, and indexes on every FK.
- Match score is derived from goals rather than stored, so it cannot drift out of sync.
- All SQL uses parameterized queries.
- MongoDB match documents embed their goals, with a `$jsonSchema` validator and an atomic `$push` for adding goals.
- Constraint failures return clear 400 responses that name the constraint.
- All 14 original tests passed against real Postgres and MongoDB.

**Errors, omissions and anti-patterns I found and patched by hand:**
- **Player-in-match gap:** the schema allowed a goal for a player whose club was not playing in that match (I inserted Salah into a match without Liverpool and it succeeded). I added `sql/03_goal_player_rule.sql`, a trigger that rejects it, and `tests/test_sql_goal_rule.py`. After the fix the same insert is rejected and all 15 tests pass.
- **Known limitations, documented but not fixed:** separate ID schemes per engine, duplicated club names in Mongo, a new DB connection per request, and no database authentication.

**Known limitations and assumptions in the delivered design:**
- Internal ids differ by engine: SQL uses `BIGINT GENERATED ALWAYS AS IDENTITY`, Mongo uses `ObjectId`. Neither is shared across engines.
- A goal's player is not forced to belong to one of the two clubs in the match. Enforcing that in SQL would need a trigger or composite key.
- Mongo embeds a **copy** of the club name in every match, so renaming a club means updating many documents. That is the deliberate denormalization trade-off.
- Each request opens its own database connection. A connection pool would be the production choice.
- Databases run without authentication and are for local use only.

## QA test summary

| Check | Result |
|---|---|
| SQL create parent and child, joined read | [ ] |
| SQL update reflected in next read | [ ] |
| SQL delete parent cascades to goals | [ ] |
| SQL orphan goal (invalid `match_id`) rejected by constraint | [ ] |
| Mongo insert full document, read in one query | [ ] |
| Mongo atomic `$push` into embedded goals | [ ] |
| Mongo delete leaves clean state | [ ] |
| DevTools or terminal shows 200 / 201 / 400 / 404 | [ ] |
| Terminal shows no driver warnings or connection leaks | [ ] |
