# Seattle Signal: Practicum Progress Update (Nov 5 - Dec 6, 2026)

**Live app:** https://seattle-signal.vercel.app | **Status page:** https://seattle-signal.vercel.app/status | **Repo:** https://github.com/ErmiyasHailemichael/seattle-signal

## Project Overview

Seattle Signal is a map of real Seattle landmarks, both famous and quirky, near wherever you are. I built it while driving for Uber and Lyft, for the passengers in the back seat. The idea is a knowledgeable local friend riding along, pointing out what's actually nearby. The problem it solves is that most tourist maps only surface the big attractions. They miss the Fremont Troll, the Wallingford Ladybug and the Giant Shoe Museum, which are the places people actually enjoy on a ride.

**Stack:** Next.js 16 (App Router, TypeScript), React 19, Mapbox GL JS (`react-map-gl`), Supercluster, Supabase (Postgres), GitHub Actions, Vercel.

## My Role

This is an instructor-approved solo project, so I own it end to end: product decisions, front-end, data pipeline, testing, CI and monitoring.

## Work Completed

- **Marker clustering:** Added Supercluster so the map stays readable as pin density grows, instead of piling up overlapping labels.
- **Near Me redesign:** Fixed the map so it recenters on the user's location. Rebuilt the nearby list as a horizontally scrollable row of cards, sorted by distance (haversine calculation).
- **Landmark data pipeline:** Wrote a discovery script and a generation script around the Google Places API (New). They run offline only. The live app never calls Google. They produced 58 landmarks across 6 batches, covering Beacon Hill, Ballard, West Seattle, First Hill, Northgate, South Park, Rainier Beach, Montlake and Daybreak Star, and I reviewed each batch by hand.
- **Testing and CI:** Wrote a Jest suite covering the distance calculation and data-integrity checks on every landmark (unique ids, valid categories, coordinates inside the Seattle area, no empty fields). It runs in GitHub Actions together with lint and build.
- **Resilience:** Added specific geolocation error handling, a fallback for Mapbox load failures, and offline detection.
- **Monitoring:** Added a public `/status` page backed by health checks that run on a scheduled GitHub Actions job, with history stored in Supabase.
- **Workflow:** Used feature branches and pull requests for the landmark batches (PR #11 and #13, among others). Also wrote the project README.

## Architecture

```
Google Places API --(offline scripts, manual review)--> src/data/landmarks.ts (static)
                                                              |
Browser --> Next.js app (Vercel) --> Mapbox map + Supercluster + Near Me
                                                              |
GitHub Actions (scheduled) --> scripts/health-check.mjs --> live URL --> Supabase --> /status
```

<!-- Optional: add a screenshot of the map and the status page, e.g. ![Map](docs/map.png) -->

## Challenges & Solutions

| Challenge | How I solved it |
|---|---|
| The map became unreadable as pins grew past 30 or 40 | Added Supercluster marker clustering |
| A monitor inside the app can't report the app being down | Ran health checks from a separate scheduled GitHub Actions job that hits the live URL from outside |
| Google Places had no descriptions for many small local spots | Kept the data static and hand-reviewed, and wrote the missing descriptions myself |
| Geolocation failures were treated as one generic error | Differentiated the error cases and added Mapbox-failure and offline handling |
| Lint error for setting state inside an effect in the offline-detection code | Reworked that logic to satisfy the React 19 / ESLint rules |

## Key Learnings

- **Technical:** Offline data generation plus static data keeps the live app fast, cheap and independent of third-party API limits. Independent monitoring needs a separate process, not a check inside the app. Data-integrity tests catch bad landmark entries before they ship.
- **Process:** Small weekly batches (12 landmarks at a time) with a review step kept quality high. PRs help even on a solo project, and I plan to reinstate the full Issue → branch → PR workflow.
- **Next:** Add real photos from places I visit, and improve error handling further.

---
*Ermiyas Hailemichael · [LinkedIn](https://linkedin.com/in/ehailemichael) · [GitHub](https://github.com/ErmiyasHailemichael)*