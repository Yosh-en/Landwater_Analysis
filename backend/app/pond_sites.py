"""
Rank candidate pond sites within a DEM by Topographic Wetness Index.

This module is deliberately pure numpy/array logic -- no file reading,
no network calls -- so it's unit-testable with small synthetic arrays.
The FastAPI endpoint (in main.py) is responsible for loading a real DEM
and converting pixel coordinates to real-world lon/lat.
"""

import numpy as np

from .hydrology import slope_degrees, flow_accumulation, topographic_wetness_index


def find_top_pond_sites(dem: np.ndarray, cell_size_m: float, top_n: int = 5) -> list[dict]:
    """
    Returns the top_n cells by TWI, each as a dict with its (row, col)
    position and the underlying numbers that justify the ranking
    (elevation, slope, accumulation, twi). Only interior cells are
    considered -- border cells have distorted slope/flow values, for
    the same reason documented in hydrology.py.

    Candidates are also required to be at least 2 cells apart from any
    higher-ranked candidate, so the result isn't just the same single
    wet hollow reported 5 times over with slightly different pixels.
    """
    slope = slope_degrees(dem, cell_size_m)
    accumulation = flow_accumulation(dem, cell_size_m)
    twi = topographic_wetness_index(dem, cell_size_m)

    rows, cols = dem.shape
    interior_mask = np.zeros((rows, cols), dtype=bool)
    interior_mask[1:-1, 1:-1] = True

    # Sort every interior cell by TWI, highest first.
    flat_indices = np.argsort(-twi, axis=None)

    candidates = []
    min_separation = 2
    for flat_index in flat_indices:
        r, c = divmod(flat_index, cols)
        if not interior_mask[r, c]:
            continue
        too_close = any(
            abs(r - existing["row"]) < min_separation and abs(c - existing["col"]) < min_separation
            for existing in candidates
        )
        if too_close:
            continue

        candidates.append({
            "row": r,
            "col": c,
            "elevation_m": float(dem[r, c]),
            "slope_degrees": float(slope[r, c]),
            "accumulation_cells": float(accumulation[r, c]),
            "catchment_area_m2": float(accumulation[r, c] * cell_size_m ** 2),
            "twi": float(twi[r, c]),
        })

        if len(candidates) >= top_n:
            break

    return candidates
