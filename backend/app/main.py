import os

import rasterio
from affine import Affine
from rasterio.warp import transform as warp_transform
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, field_validator

from .db import get_conn
from .dem import crop_to_valid
from .pond_sites import find_top_pond_sites
from .runoff import curve_number, direct_runoff_mm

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

# The pilot AOI's own cell size and already-reprojected DEM, produced by
# scripts/clip_dem.py + scripts/analyze_pilot_aoi.py. v1 scope is
# deliberately limited to this one pre-downloaded region -- dynamically
# fetching and reprojecting a DEM for an arbitrary user-drawn polygon
# anywhere on Earth is real engineering work (picking the right tile(s),
# handling tiles that straddle a boundary, caching) that's an explicit
# next step, not something this endpoint claims to already do.
PILOT_DEM_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "pilot_aoi_utm.tif")

# A single representative hydrologic soil group for the whole pilot AOI
# (measured via scripts/fetch_soil_and_estimate_runoff.py: 24.9% clay,
# 33.6% sand at the AOI centroid -> group B). Querying SoilGrids live,
# per candidate site, on every API call would make this endpoint's
# latency and reliability depend on an external service for a value
# that barely varies across an 11km patch -- a deliberate simplification,
# overridable via the hydrologic_soil_group query parameter.
DEFAULT_HYDROLOGIC_SOIL_GROUP = "B"
DEFAULT_LAND_USE = "row_crops"
DEFAULT_CONDITION = "poor"


@app.get("/pond-sites")
def pond_sites(
    top_n: int = 5,
    rainfall_mm: float = 75.0,
    hydrologic_soil_group: str = DEFAULT_HYDROLOGIC_SOIL_GROUP,
    land_use: str = DEFAULT_LAND_USE,
    condition: str = DEFAULT_CONDITION,
):
    """
    Rank the top candidate dug-out pond sites in the Chhatarpur pilot
    AOI by Topographic Wetness Index, and estimate the direct runoff a
    given rainfall event would produce there under the SCS-CN method.
    """
    if not os.path.exists(PILOT_DEM_PATH):
        raise HTTPException(
            500,
            "Pilot DEM not found on this server. Run scripts/clip_dem.py "
            "and scripts/analyze_pilot_aoi.py first to generate it.",
        )

    with rasterio.open(PILOT_DEM_PATH) as src:
        dem_raw = src.read(1).astype(float)
        cell_size_m = src.res[0]
        transform = src.transform
        crs = src.crs

    dem, row_offset, col_offset = crop_to_valid(dem_raw)
    cropped_transform = transform * Affine.translation(col_offset, row_offset)

    candidates = find_top_pond_sites(dem, cell_size_m, top_n=top_n)

    try:
        cn = curve_number(land_use, condition, hydrologic_soil_group)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    results = []
    for candidate in candidates:
        # Pixel center in the cropped array's own row/col -> real-world
        # UTM coordinates -> WGS84 lon/lat, via the same affine transform
        # rasterio/GDAL use everywhere else in this project.
        utm_x, utm_y = cropped_transform * (candidate["col"] + 0.5, candidate["row"] + 0.5)
        lon, lat = warp_transform(crs, "EPSG:4326", [utm_x], [utm_y])
        runoff_mm = direct_runoff_mm(rainfall_mm, cn)

        results.append({
            "longitude": round(lon[0], 6),
            "latitude": round(lat[0], 6),
            "elevation_m": round(candidate["elevation_m"], 1),
            "slope_degrees": round(candidate["slope_degrees"], 2),
            "catchment_area_hectares": round(candidate["catchment_area_m2"] / 10000, 2),
            "topographic_wetness_index": round(candidate["twi"], 2),
            "hydrologic_soil_group": hydrologic_soil_group.upper(),
            "curve_number": cn,
            "rainfall_mm": rainfall_mm,
            "estimated_runoff_mm": round(runoff_mm, 1),
        })

    return {"pilot_region": "Chhatarpur, Madhya Pradesh", "candidate_sites": results}