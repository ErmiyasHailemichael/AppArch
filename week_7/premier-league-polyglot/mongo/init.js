// Premier League match tracker: MongoDB setup (runs once on first container start).
// One document per match. Goals and club names are EMBEDDED so a full match is one read.

db = db.getSiblingDB('premier_league');

const clubSchema = {
  bsonType: 'object',
  required: ['name', 'short_name'],
  properties: {
    name: { bsonType: 'string' },
    short_name: { bsonType: 'string' }
  }
};

db.createCollection('matches', {
  validator: {
    $jsonSchema: {
      bsonType: 'object',
      required: ['home_club', 'away_club', 'kickoff', 'status', 'goals'],
      properties: {
        home_club: clubSchema,
        away_club: clubSchema,
        kickoff: { bsonType: 'date' },
        status: { enum: ['scheduled', 'live', 'finished'] },
        goals: {
          bsonType: 'array',
          items: {
            bsonType: 'object',
            required: ['scorer', 'club', 'minute'],
            properties: {
              scorer: { bsonType: 'string' },
              club: { bsonType: 'string' },
              minute: { bsonType: 'number', minimum: 1, maximum: 130 },
              own_goal: { bsonType: 'bool' }
            }
          }
        }
      }
    }
  }
});

// Indexes that match the read patterns: newest first, filter by status, find a scorer.
db.matches.createIndex({ kickoff: -1 });
db.matches.createIndex({ status: 1, kickoff: -1 });
db.matches.createIndex({ 'goals.scorer': 1 });

// Sample data only: mirrors the SQL seed and is made up for testing.
const now = new Date();
db.matches.insertMany([
  {
    home_club: { name: 'Arsenal', short_name: 'ARS' },
    away_club: { name: 'Chelsea', short_name: 'CHE' },
    kickoff: new Date('2026-08-22T15:00:00Z'),
    status: 'finished',
    goals: [
      { scorer: 'Bukayo Saka', club: 'Arsenal', minute: 23, own_goal: false },
      { scorer: 'Cole Palmer', club: 'Chelsea', minute: 41, own_goal: false },
      { scorer: 'Declan Rice', club: 'Arsenal', minute: 78, own_goal: false }
    ],
    created_at: now,
    updated_at: now
  },
  {
    home_club: { name: 'Liverpool', short_name: 'LIV' },
    away_club: { name: 'Arsenal', short_name: 'ARS' },
    kickoff: new Date('2026-09-12T15:00:00Z'),
    status: 'finished',
    goals: [
      { scorer: 'Mohamed Salah', club: 'Liverpool', minute: 12, own_goal: false },
      { scorer: 'Bukayo Saka', club: 'Arsenal', minute: 55, own_goal: false }
    ],
    created_at: now,
    updated_at: now
  }
]);
