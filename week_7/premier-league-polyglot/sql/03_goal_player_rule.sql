-- Business rule: a goal's player must play for one of the two clubs in that match.
-- A CHECK or foreign key cannot express this (it spans goals, players and matches),
-- so it is enforced with a trigger.
--
-- If match_id or player_id does not exist, the trigger stays quiet and lets the
-- foreign keys reject the row, so those errors keep their original constraint names.

CREATE FUNCTION check_goal_player_in_match() RETURNS trigger AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM matches WHERE id = NEW.match_id)
       AND EXISTS (SELECT 1 FROM players WHERE id = NEW.player_id)
       AND NOT EXISTS (
            SELECT 1
            FROM matches m
            JOIN players p ON p.id = NEW.player_id
            WHERE m.id = NEW.match_id
              AND p.club_id IN (m.home_club_id, m.away_club_id)
       )
    THEN
        RAISE EXCEPTION 'player % does not play for either club in match %', NEW.player_id, NEW.match_id
            USING ERRCODE = 'check_violation', CONSTRAINT = 'trg_goal_player_in_match';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_goal_player_in_match
    BEFORE INSERT OR UPDATE OF match_id, player_id ON goals
    FOR EACH ROW EXECUTE FUNCTION check_goal_player_in_match();
