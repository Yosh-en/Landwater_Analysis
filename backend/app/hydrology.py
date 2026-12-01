"""
Terrain analysis: slope and D8 flow direction.

These operate on a 2D numpy array of elevation values (a DEM tile), where
rows increase downward (south) and columns increase rightward (east) --
the same orientation GDAL/rasterio give you when you read a GeoTIFF.

Edge handling: cells on the border of the array don't have a full 3x3
neighborhood. We pad the array by replicating the edge row/column
("edge" padding). This is a known simplification -- it slightly distorts
the slope and flow direction of border cells. In practice you download a
DEM tile with a buffer margin around your real area of interest and
discard the buffer after computing slope/flow direction, which avoids
this entirely. The tests below only check interior cells for this reason.
"""

import numpy as np

_SQRT2 = float(np.sqrt(2))

# D8 neighbor offsets: (row_offset, col_offset, distance_in_cell_size_units).
# Diagonal neighbors are sqrt(2) times farther away than orthogonal ones.
_D8_NEIGHBORS = [
    (-1, -1, _SQRT2), (-1, 0, 1.0), (-1, 1, _SQRT2),
    (0, -1, 1.0),                   (0, 1, 1.0),
    (1, -1, _SQRT2),  (1, 0, 1.0),  (1, 1, _SQRT2),
]


def slope_degrees(dem: np.ndarray, cell_size_m: float) -> np.ndarray:
    """
    Horn's method (the same formula ArcGIS and QGIS use) for slope, in degrees.

    For each cell, look at its 3x3 neighborhood:
        a b c
        d e f
        g h i
    and estimate the rate of elevation change in the x and y directions,
    then combine them into a single slope angle.
    """
    padded = np.pad(dem, pad_width=1, mode="edge")

    a = padded[:-2, :-2]
    b = padded[:-2, 1:-1]
    c = padded[:-2, 2:]
    d = padded[1:-1, :-2]
    f = padded[1:-1, 2:]
    g = padded[2:, :-2]
    h = padded[2:, 1:-1]
    i = padded[2:, 2:]

    dz_dx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * cell_size_m)
    dz_dy = ((g + 2 * h + i) - (a + 2 * b + c)) / (8 * cell_size_m)

    slope_rad = np.arctan(np.sqrt(dz_dx ** 2 + dz_dy ** 2))
    return np.degrees(slope_rad)


def flow_direction_d8(dem: np.ndarray, cell_size_m: float):
    """
    For each cell, find the steepest-downhill of its 8 neighbors.

    Returns (flow_to, is_sink):
      - flow_to[r, c] is the (dr, dc) offset of the neighbor water flows
        to, or None if there is no strictly-downhill neighbor at all.
      - is_sink[r, c] is True wherever flow_to is None.

    A True in is_sink doesn't only mean "this is a real depression" --
    a perfectly flat cell has no strictly-downhill neighbor either, so
    it shows up here too. Telling those two apart (and routing flow
    across flat areas) is a known next step, usually solved with a
    priority-flood fill -- this function deliberately does not attempt
    that; it only tells you where simple steepest-descent breaks down.
    """
    rows, cols = dem.shape
    flow_to = np.empty((rows, cols), dtype=object)
    is_sink = np.zeros((rows, cols), dtype=bool)

    for r in range(rows):
        for c in range(cols):
            best_drop = 0.0
            best_dir = None
            for dr, dc, dist in _D8_NEIGHBORS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols:
                    drop = (dem[r, c] - dem[nr, nc]) / (dist * cell_size_m)
                    if drop > best_drop:
                        best_drop = drop
                        best_dir = (dr, dc)
            flow_to[r, c] = best_dir
            is_sink[r, c] = best_dir is None

    return flow_to, is_sink


def fill_single_cell_pits(dem: np.ndarray) -> np.ndarray:
    """
    Raise any cell that is lower than ALL eight of its neighbors up to
    the lowest of those neighbors.

    This is a deliberately minimal fix for the single most obvious kind
    of bad data point (one isolated low cell -- often a DEM noise
    artifact). It does NOT fully solve the depression problem: after
    this runs, the filled cell is merely *tied* with its lowest
    neighbor, not routed anywhere, and a depression spanning more than
    one cell (a real valley with no outlet) isn't touched at all. Fully
    solving that needs a priority-flood fill, which is a known,
    explicitly out-of-scope-for-now next step.
    """
    filled = dem.copy()
    rows, cols = dem.shape
    padded = np.pad(dem, pad_width=1, mode="edge")

    for r in range(rows):
        for c in range(cols):
            neighborhood = padded[r:r + 3, c:c + 3].flatten()
            neighbors = np.delete(neighborhood, 4)  # drop the center cell
            lowest_neighbor = neighbors.min()
            if dem[r, c] < lowest_neighbor:
                filled[r, c] = lowest_neighbor

    return filled

def flow_accumulation(dem: np.ndarray, cell_size_m: float) -> np.ndarray:
    """
    For each cell, count how many cells' worth of water eventually drains
    through it (including itself) -- i.e. its upstream contributing area,
    in units of "number of cells." Multiply by cell_size_m**2 to get it
    in square meters.

    This is built directly on flow_direction_d8: every cell starts by
    accounting for its own 1 cell of area, then we visit cells from
    highest elevation to lowest, handing each cell's running total
    downhill to whichever neighbor it flows into. Processing strictly
    highest-to-lowest guarantees that by the time we add a cell's total
    to its downstream neighbor, that cell has already received
    everything flowing into IT from further upstream.
    """
    flow_to, _ = flow_direction_d8(dem, cell_size_m)
    rows, cols = dem.shape
    accumulation = np.ones((rows, cols), dtype=float)

    order = np.argsort(-dem, axis=None)  # flat indices, highest elevation first
    for flat_index in order:
        r, c = divmod(flat_index, cols)
        direction = flow_to[r, c]
        if direction is not None:
            dr, dc = direction
            accumulation[r + dr, c + dc] += accumulation[r, c]

    return accumulation

def topographic_wetness_index(dem: np.ndarray, cell_size_m: float) -> np.ndarray:
    """
    TWI = ln(specific_catchment_area / tan(slope)).

    High TWI means: a lot of upstream area drains through this cell
    (large catchment area) AND it's nearly flat (small tan(slope)), so
    water that arrives tends to stay rather than keep flowing through.
    That combination -- "water collects here and doesn't leave quickly"
    -- is exactly the signature of a good dug-out pond site.

    specific_catchment_area is the upstream contributing area per unit
    width of the cell's downslope edge: (accumulation in cells) *
    cell_size_m gives contributing area (m^2) divided by cell_size_m
    (the edge width), which is just accumulation * cell_size_m.

    Perfectly flat cells have tan(slope) == 0, which would make this
    blow up to infinity. We floor tan(slope) at a small epsilon instead
    -- a standard, documented simplification (real flat areas do still
    get a very high, but finite, TWI, which is the physically sensible
    outcome anyway).
    """
    accumulation = flow_accumulation(dem, cell_size_m)
    slope_deg = slope_degrees(dem, cell_size_m)

    specific_catchment_area = accumulation * cell_size_m
    tan_slope = np.tan(np.radians(slope_deg))
    tan_slope_floored = np.maximum(tan_slope, 1e-3)

    return np.log(specific_catchment_area / tan_slope_floored)
