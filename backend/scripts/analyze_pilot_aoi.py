"""
Reproject the clipped pilot AOI from geographic coordinates (degrees)
into a local UTM zone (meters), then run our slope and D8 flow
direction functions on it for the first time on real terrain.

Why reproject at all: a degree of longitude is shorter than a degree
of latitude almost everywhere on Earth (they only match at the
equator). Our slope/flow-direction code assumes square, meter-sized
cells -- feeding it raw degree spacing as if it were meters would
silently distort every result. UTM zones are built specifically so
that, within one zone, a map unit is very close to one real meter in
both directions.

Chhatarpur (~79.6 deg E) falls in UTM zone 43N -- EPSG:32643.

Run from backend/, with the venv active:
    python scripts/analyze_pilot_aoi.py
"""

import sys
from pathlib import Path

# Make the "app" package (in backend/, one level up from scripts/)
# importable regardless of where this script is run from.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import rasterio
from rasterio.warp import calculate_default_transform, reproject, Resampling

from app.hydrology import slope_degrees, flow_direction_d8, flow_accumulation, topographic_wetness_index

SOURCE_FILE = "data/pilot_aoi.tif"
REPROJECTED_FILE = "data/pilot_aoi_utm.tif"
UTM_CRS = "EPSG:32643"  # UTM zone 43N -- covers ~78-84 deg E, Northern Hemisphere


def reproject_to_utm():
    with rasterio.open(SOURCE_FILE) as src:
        transform, width, height = calculate_default_transform(
            src.crs, UTM_CRS, src.width, src.height, *src.bounds
        )
        profile = src.profile.copy()
        # float32/64 so we can use NaN as "no data" -- Warping a lat/lon
        # grid into UTM rotates it slightly, so the output rectangle has
        # small corner patches outside the original footprint. Those must
        # be marked NaN, not silently left as 0 (which would look like a
        # real, enormous cliff at the edge of the data).
        profile.update(
            crs=UTM_CRS,
            transform=transform,
            width=width,
            height=height,
            dtype="float32",
            nodata=np.nan,
        )

        with rasterio.open(REPROJECTED_FILE, "w", **profile) as dst:
            reproject(
                source=rasterio.band(src, 1),
                destination=rasterio.band(dst, 1),
                src_transform=src.transform,
                src_crs=src.crs,
                dst_transform=transform,
                dst_crs=UTM_CRS,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
            )


def crop_to_valid(dem):
    """
    Peel off rows/columns from the outside until every remaining row and
    column is NaN-free. This removes exactly the corner padding the
    reprojection introduces, leaving only real elevation data.
    """
    top, bottom = 0, dem.shape[0]
    left, right = 0, dem.shape[1]
    changed = True
    while changed:
        changed = False
        if top < bottom and np.any(np.isnan(dem[top, left:right])):
            top += 1
            changed = True
        if bottom > top and np.any(np.isnan(dem[bottom - 1, left:right])):
            bottom -= 1
            changed = True
        if left < right and np.any(np.isnan(dem[top:bottom, left])):
            left += 1
            changed = True
        if right > left and np.any(np.isnan(dem[top:bottom, right - 1])):
            right -= 1
            changed = True
    return dem[top:bottom, left:right]


def main():
    reproject_to_utm()

    with rasterio.open(REPROJECTED_FILE) as src:
        dem_raw = src.read(1).astype(float)
        cell_size_m = src.res[0]  # should now be ~30m, and square
        print(f"Reprojected to {UTM_CRS}")
        print(f"Raw shape (includes corner padding): {dem_raw.shape}")

    dem = crop_to_valid(dem_raw)
    print(f"Cropped to valid data only: {dem.shape}, cell size: {cell_size_m:.2f}m x {cell_size_m:.2f}m")
    print(f"Elevation range: {dem.min():.1f}m to {dem.max():.1f}m")

    slope = slope_degrees(dem, cell_size_m)
    flow_to, is_sink = flow_direction_d8(dem, cell_size_m)

    interior_slope = slope[1:-1, 1:-1]
    interior_sinks = is_sink[1:-1, 1:-1]

    print()
    print("--- Slope ---")
    print(f"Mean:   {interior_slope.mean():.2f} degrees")
    print(f"Median: {np.median(interior_slope):.2f} degrees")
    print(f"Max:    {interior_slope.max():.2f} degrees")

    print()
    print("--- Flow direction ---")
    total_interior_cells = interior_sinks.size
    sink_fraction = interior_sinks.sum() / total_interior_cells
    print(f"Sink cells (no strictly-downhill neighbor): {interior_sinks.sum()} / {total_interior_cells} ({sink_fraction:.1%})")

    accumulation = flow_accumulation(dem, cell_size_m)
    twi = topographic_wetness_index(dem, cell_size_m)
    interior_accumulation = accumulation[1:-1, 1:-1]
    interior_twi = twi[1:-1, 1:-1]

    print()
    print("--- Flow accumulation (in cells; multiply by cell area for m^2) ---")
    print(f"Max:    {interior_accumulation.max():.0f} cells ({interior_accumulation.max() * cell_size_m**2 / 10000:.2f} hectares)")
    print(f"Median: {np.median(interior_accumulation):.1f} cells")

    print()
    print("--- Topographic Wetness Index ---")
    print(f"Mean:   {interior_twi.mean():.2f}")
    print(f"Max:    {interior_twi.max():.2f}")
    top_r, top_c = np.unravel_index(np.argmax(interior_twi), interior_twi.shape)
    print(f"Highest-TWI cell (candidate pond site): row {top_r + 1}, col {top_c + 1} "
          f"(elevation {dem[top_r + 1, top_c + 1]:.1f}m, slope {slope[top_r + 1, top_c + 1]:.2f} deg, "
          f"accumulation {accumulation[top_r + 1, top_c + 1]:.0f} cells)")


if __name__ == "__main__":
    main()
