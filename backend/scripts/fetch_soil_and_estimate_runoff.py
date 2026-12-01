"""
Pull real sand/clay percentages for the pilot AOI from SoilGrids (ISRIC),
estimate a hydrologic soil group from them, then run a representative
rainfall event through the SCS-CN runoff model.

SoilGrids values come back as whole numbers scaled by 10 (e.g. a reading
of 215 means 21.5%) -- see https://rest.isric.org/soilgrids/v2.0/docs.

Run from backend/, with the venv active:
    python scripts/fetch_soil_and_estimate_runoff.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests

from app.runoff import curve_number, estimate_hydrologic_soil_group, direct_runoff_mm

# Centroid of the pilot AOI (79.55-79.65 deg E, 24.85-24.95 deg N).
LON, LAT = 79.60, 24.90

SOILGRIDS_URL = "https://rest.isric.org/soilgrids/v2.0/properties/query"


def fetch_soil_fractions(lon: float, lat: float) -> dict:
    response = requests.get(
        SOILGRIDS_URL,
        params={
            "lon": lon,
            "lat": lat,
            "property": ["clay", "sand"],
            "depth": "0-5cm",
            "value": "mean",
        },
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()

    fractions = {}
    for layer in data["properties"]["layers"]:
        name = layer["name"]  # "clay" or "sand"
        depth_entry = layer["depths"][0]  # the single "0-5cm" depth we asked for
        raw_value = depth_entry["values"]["mean"]
        fractions[name] = raw_value / 10  # SoilGrids scales by 10
    return fractions


def main():
    print(f"Querying SoilGrids at lon={LON}, lat={LAT} ...")
    fractions = fetch_soil_fractions(LON, LAT)
    clay_pct = fractions["clay"]
    sand_pct = fractions["sand"]
    print(f"Clay: {clay_pct:.1f}%, Sand: {sand_pct:.1f}%")

    hsg = estimate_hydrologic_soil_group(sand_pct, clay_pct)
    print(f"Estimated hydrologic soil group: {hsg}")

    # Rainfed smallholder farmland with no conservation practices in
    # place -- the realistic default land-use/condition for this region.
    cn = curve_number("row_crops", "poor", hsg)
    print(f"Curve Number (row crops, poor condition, group {hsg}): {cn}")

    # A representative heavy monsoon downpour for this region -- a
    # single intense event, the kind that actually fills a dug-out pond.
    for rainfall_mm in (25, 50, 75, 100):
        runoff_mm = direct_runoff_mm(rainfall_mm, cn)
        print(f"  Rainfall {rainfall_mm:>3}mm -> runoff {runoff_mm:.1f}mm "
              f"({runoff_mm / rainfall_mm:.0%} of rainfall becomes runoff)")


if __name__ == "__main__":
    main()
