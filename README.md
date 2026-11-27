# Land Analysis

Farm-pond site-screening platform. Phase 1: a FastAPI backend backed by
PostGIS, with one real endpoint — true geodesic plot area — that already
fixes the main bug in the old Flutter-only version (which overstated area
by ~6-14% depending on latitude, because it used a flat degrees-to-metres
conversion instead of true spherical/ellipsoidal geometry).

## Phase 1 scope

- `GET /health` — liveness check.
- `POST /area` — given a polygon (list of `[longitude, latitude]` points),
  returns its true area in m², acres and hectares, using PostGIS's
  `geography` type (ellipsoidal area) instead of a flat approximation.
- Polygon validation (`ST_IsValid`) — a self-crossing shape is rejected
  with a clear error instead of silently returning a wrong number.

Nothing here is Flutter/mobile yet — Phase 1 is pure backend, tested
through FastAPI's auto-generated docs page and pytest.

## Prerequisites

- Docker + Docker Compose (for PostGIS)
- Python 3.11+

## Running it

```bash
# 1. Start PostGIS
docker compose up -d
docker compose ps        # wait until db shows "healthy"

# 2. Set up the Python backend
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 3. Set the database connection (or copy ../.env.example to ../.env
#    and use a tool like python-dotenv / direnv if you prefer)
export DATABASE_URL="postgresql://land:land@localhost:5432/landanalysis"

# 4. Run the API
uvicorn app.main:app --reload --app-dir .
```

Open **http://localhost:8000/docs** — FastAPI's interactive docs. Try
`POST /area` with a body like:

```json
{
  "coordinates": [
    [73.8567, 18.5204],
    [73.8577, 18.5204],
    [73.8577, 18.5214],
    [73.8567, 18.5214]
  ]
}
```

(That's a small square near Pune — swap in coordinates from a real plot
you know the area of, e.g. measured in Google Earth, to sanity-check the
result yourself.)

## Running the tests

```bash
cd backend
pytest
```

The tests need the PostGIS container running (`docker compose up -d` from
the repo root first), since area/validity calculations happen in the
database, not in pure Python.

## Why PostGIS's `geography` type, not `geometry`

`geometry` treats coordinates as flat x/y on a plane — fine for small-scale
engineering drawings, wrong for latitude/longitude, where the real distance
covered by one degree of longitude shrinks as you move away from the
equator. `geography` measures on the actual curved surface of the Earth,
so `ST_Area(geography)` gives true square metres anywhere on the globe.
That's the one-sentence answer for "why PostGIS over Firestore/MongoDB"
and "geography vs geometry" in an interview.

## What's NOT in Phase 1 (on purpose)

- Firebase auth / saved plots — Phase 1 is single-endpoint, no users yet.
- DEM / slope / D8 / catchment — Phase 2.
- Runoff, water balance, pond volume, scoring — Phase 3.
- Reports, map layers — Phase 4.
- Deployment, load testing, validation against real ponds — Phase 5.

See the project plan doc for the full roadmap.

## Secrets

Nothing in this repo is hard-coded. `DATABASE_URL` comes from the
environment. When Phase 1.5 adds Firebase auth, its config goes in `.env`
too (which is gitignored) — never in source, never in `AndroidManifest.xml`
the way the old prototype had it.
