"""
Phase 1 tests. These need a running PostGIS database (see README) because
ST_Area / ST_IsValid are database functions, not pure Python — that's the
trade-off of letting PostGIS do the geodesic math for us instead of
hand-rolling it.
"""
import os

from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", "postgresql://land:land@localhost:5432/landanalysis")

from app.main import app  # noqa: E402  (import after env var is set)

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_area_of_a_known_square_near_the_equator():
    # Roughly a 1km x 1km square near the equator, where 1 degree of
    # longitude and 1 degree of latitude are both close to 111.32 km and
    # 110.57 km respectively — so this should come out close to 1,000,000 m^2.
    # We allow a generous tolerance because "roughly a square" in degrees
    # isn't exactly a square in metres.
    square = {
        "coordinates": [
            [0.0, 0.0],
            [0.009, 0.0],
            [0.009, 0.009],
            [0.0, 0.009],
        ]
    }
    response = client.post("/area", json=square)
    assert response.status_code == 200
    area_m2 = response.json()["area_m2"]
    assert 850_000 < area_m2 < 1_050_000


def test_rejects_too_few_points():
    response = client.post("/area", json={"coordinates": [[0.0, 0.0], [1.0, 1.0]]})
    assert response.status_code == 422  # Pydantic validation error


def test_rejects_self_crossing_polygon():
    # A bowtie / figure-eight shape: this is a classic "invalid polygon"
    # that a naive area formula would silently compute garbage for.
    bowtie = {
        "coordinates": [
            [0.0, 0.0],
            [1.0, 1.0],
            [1.0, 0.0],
            [0.0, 1.0],
        ]
    }
    response = client.post("/area", json=bowtie)
    assert response.status_code == 400
