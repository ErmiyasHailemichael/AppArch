-- Premier League match tracker: relational schema (PostgreSQL, 3NF)
-- Scores are NOT stored: they are derived from the goals table, so there is no
-- redundant column that could drift out of sync (3NF).

CREATE TABLE clubs (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        TEXT        NOT NULL,
    short_name  CHAR(3)     NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_clubs_name       UNIQUE (name),
    CONSTRAINT uq_clubs_short_name UNIQUE (short_name)
);

CREATE TABLE players (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    club_id       BIGINT      NOT NULL,
    name          TEXT        NOT NULL,
    position      TEXT        NOT NULL,
    shirt_number  SMALLINT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_players_club      FOREIGN KEY (club_id) REFERENCES clubs (id) ON DELETE RESTRICT,
    CONSTRAINT chk_players_position CHECK (position IN ('GK', 'DF', 'MF', 'FW')),
    CONSTRAINT chk_players_shirt    CHECK (shirt_number BETWEEN 1 AND 99),
    CONSTRAINT uq_players_shirt     UNIQUE (club_id, shirt_number)
);

CREATE TABLE matches (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    home_club_id  BIGINT      NOT NULL,
    away_club_id  BIGINT      NOT NULL,
    kickoff       TIMESTAMPTZ NOT NULL,
    status        TEXT        NOT NULL DEFAULT 'scheduled',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_matches_home      FOREIGN KEY (home_club_id) REFERENCES clubs (id) ON DELETE RESTRICT,
    CONSTRAINT fk_matches_away      FOREIGN KEY (away_club_id) REFERENCES clubs (id) ON DELETE RESTRICT,
    CONSTRAINT chk_different_clubs  CHECK (home_club_id <> away_club_id),
    CONSTRAINT chk_matches_status   CHECK (status IN ('scheduled', 'live', 'finished'))
);

CREATE TABLE goals (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    match_id   BIGINT      NOT NULL,
    player_id  BIGINT      NOT NULL,
    minute     SMALLINT    NOT NULL,
    own_goal   BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_goals_match   FOREIGN KEY (match_id)  REFERENCES matches (id) ON DELETE CASCADE,
    CONSTRAINT fk_goals_player  FOREIGN KEY (player_id) REFERENCES players (id) ON DELETE RESTRICT,
    CONSTRAINT chk_goals_minute CHECK (minute BETWEEN 1 AND 130)
);

-- Indexes on every foreign key (Postgres does not create these automatically)
-- plus the column the list endpoint sorts by.
CREATE INDEX idx_players_club_id    ON players (club_id);
CREATE INDEX idx_matches_home_club  ON matches (home_club_id);
CREATE INDEX idx_matches_away_club  ON matches (away_club_id);
CREATE INDEX idx_matches_kickoff    ON matches (kickoff DESC);
CREATE INDEX idx_goals_match_id     ON goals (match_id);
CREATE INDEX idx_goals_player_id    ON goals (player_id);

-- Keep updated_at honest on every UPDATE.
CREATE FUNCTION set_updated_at() RETURNS trigger AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_clubs_updated   BEFORE UPDATE ON clubs   FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_players_updated BEFORE UPDATE ON players FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_matches_updated BEFORE UPDATE ON matches FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_goals_updated   BEFORE UPDATE ON goals   FOR EACH ROW EXECUTE FUNCTION set_updated_at();
