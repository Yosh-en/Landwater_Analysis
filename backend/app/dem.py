"""
Shared DEM-array helpers used by both the pilot-AOI analysis script and
the /pond-sites API endpoint, so the two can't silently drift apart.
"""

import numpy as np


def crop_to_valid(dem: np.ndarray) -> tuple[np.ndarray, int, int]:
    """
    Peel off rows/columns from the outside until every remaining row and
    column is NaN-free, removing the corner padding that reprojecting a
    lat/lon grid into UTM introduces (see analyze_pilot_aoi.py for why).

    Returns (cropped_array, row_offset, col_offset) -- the offsets are
    needed by any caller that has to translate a (row, col) position in
    the cropped array back into real-world coordinates using the
    original DEM's affine transform.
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
    return dem[top:bottom, left:right], top, left
