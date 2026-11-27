from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, field_validator

from .db import get_conn

app = FastAPI(title="Land Analysis API", version="0.1.0")


class Plot(BaseModel):
    # A list of [longitude, latitude] pairs, in order, tracing the plot's boundary.
    # Longitude first to match GeoJSON / PostGIS convention (x, y) — a common
    # source of bugs, so it's worth saying out loud.
    coordinates: list[list[float]]

    @field_validator("coordinates")
    @classmethod
    def must_have_enough_points(cls, v):
        if len(v) < 3:
            raise ValueError("A plot needs at least 3 points to form a shape.")
        for pt in v:
            if len(pt) != 2:
                raise ValueError("Each point must be exactly [longitude, latitude].")
        return v


def _to_wkt_polygon(coordinates: list[list[float]]) -> str:
    """Turn a list of [lng, lat] points into a WKT POLYGON string, closing
    the ring if the caller didn't repeat the first point at the end."""
    ring = coordinates if coordinates[0] == coordinates[-1] else coordinates + [coordinates[0]]
    coord_text = ", ".join(f"{lng} {lat}" for lng, lat in ring)
    return f"POLYGON(({coord_text}))"


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/area")
def area(plot: Plot):
    """Compute the true geodesic area of a plot, in square metres.

    This is the fix for the old app's bug: that version ran the shoelace
    formula on raw lat/long degrees and multiplied by a flat 111139^2
    constant, which overstates area away from the equator (roughly +6%
    around Pune, +14% around Delhi) because a degree of longitude shrinks
    as you move away from the equator, and the flat constant never
    accounts for that.

    PostGIS's `geography` type fixes this by measuring area on the actual
    curved surface of the Earth (an ellipsoid model) instead of treating
    lat/long as if they were flat x/y metres.
    """
    wkt = _to_wkt_polygon(plot.coordinates)

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT ST_IsValid(ST_GeomFromText(%s, 4326))", (wkt,))
        (is_valid,) = cur.fetchone()
        if not is_valid:
            raise HTTPException(
                400,
                "That shape isn't valid — its edges probably cross "
                "themselves. Try redrawing it.",
            )

        cur.execute("SELECT ST_Area(ST_GeogFromText(%s))", (wkt,))
        (area_m2,) = cur.fetchone()

    return {
        "area_m2": round(area_m2, 2),
        "area_acres": round(area_m2 / 4046.86, 3),
        "area_hectares": round(area_m2 / 10000, 3),
    }
