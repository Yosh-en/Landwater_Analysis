"""
Clip the full 1x1 degree Copernicus DEM tile down to our actual pilot
area of interest, and save it as a much smaller local GeoTIFF.

Run from backend/, with the venv active:
    python scripts/clip_dem.py
"""

import rasterio
from rasterio.windows import from_bounds

# Our pilot AOI: a patch of rural farmland southwest of Chhatarpur town,
# Madhya Pradesh. (west, south, east, north) in degrees.
AOI_BOUNDS = (79.55, 24.85, 79.65, 24.95)

SOURCE_TILE = "data/chhatarpur_tile.tif"
OUTPUT_FILE = "data/pilot_aoi.tif"


def main():
    with rasterio.open(SOURCE_TILE) as src:
        window = from_bounds(*AOI_BOUNDS, transform=src.transform)
        window = window.round_lengths().round_offsets()

        data = src.read(1, window=window)
        transform = src.window_transform(window)

        print(f"Clipped shape: {data.shape} (rows, cols)")
        print(f"Elevation range: {data.min():.1f}m to {data.max():.1f}m")
        print(f"Pixel size: {src.res[0]:.6f} x {src.res[1]:.6f} degrees")

        profile = src.profile.copy()
        profile.update(
            height=data.shape[0],
            width=data.shape[1],
            transform=transform,
        )

        with rasterio.open(OUTPUT_FILE, "w", **profile) as dst:
            dst.write(data, 1)

    print(f"Saved: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
