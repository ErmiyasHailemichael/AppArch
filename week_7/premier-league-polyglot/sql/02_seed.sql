-- Sample data only: the fixtures and scorelines below are made up for testing.

INSERT INTO clubs (name, short_name) VALUES
    ('Arsenal',   'ARS'),
    ('Chelsea',   'CHE'),
    ('Liverpool', 'LIV');

INSERT INTO players (club_id, name, position, shirt_number) VALUES
    ((SELECT id FROM clubs WHERE short_name = 'ARS'), 'Bukayo Saka',      'FW', 7),
    ((SELECT id FROM clubs WHERE short_name = 'ARS'), 'Declan Rice',      'MF', 41),
    ((SELECT id FROM clubs WHERE short_name = 'CHE'), 'Cole Palmer',      'MF', 20),
    ((SELECT id FROM clubs WHERE short_name = 'CHE'), 'Enzo Fernandez',   'MF', 8),
    ((SELECT id FROM clubs WHERE short_name = 'LIV'), 'Mohamed Salah',    'FW', 11),
    ((SELECT id FROM clubs WHERE short_name = 'LIV'), 'Virgil van Dijk',  'DF', 4);

INSERT INTO matches (home_club_id, away_club_id, kickoff, status) VALUES
    ((SELECT id FROM clubs WHERE short_name = 'ARS'), (SELECT id FROM clubs WHERE short_name = 'CHE'), '2026-08-22 15:00:00+00', 'finished'),
    ((SELECT id FROM clubs WHERE short_name = 'LIV'), (SELECT id FROM clubs WHERE short_name = 'ARS'), '2026-09-12 15:00:00+00', 'finished');

INSERT INTO goals (match_id, player_id, minute, own_goal) VALUES
    ((SELECT id FROM matches WHERE kickoff = '2026-08-22 15:00:00+00'), (SELECT id FROM players WHERE name = 'Bukayo Saka'),   23, FALSE),
    ((SELECT id FROM matches WHERE kickoff = '2026-08-22 15:00:00+00'), (SELECT id FROM players WHERE name = 'Cole Palmer'),   41, FALSE),
    ((SELECT id FROM matches WHERE kickoff = '2026-08-22 15:00:00+00'), (SELECT id FROM players WHERE name = 'Declan Rice'),   78, FALSE),
    ((SELECT id FROM matches WHERE kickoff = '2026-09-12 15:00:00+00'), (SELECT id FROM players WHERE name = 'Mohamed Salah'), 12, FALSE),
    ((SELECT id FROM matches WHERE kickoff = '2026-09-12 15:00:00+00'), (SELECT id FROM players WHERE name = 'Bukayo Saka'),   55, FALSE);
