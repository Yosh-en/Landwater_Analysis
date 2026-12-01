import numpy as np

from app.hydrology import slope_degrees, flow_direction_d8, fill_single_cell_pits, flow_accumulation, topographic_wetness_index


def test_slope_on_a_known_tilted_plane():
    # A 10x10 grid tilted only in the x (column) direction: elevation
    # rises by 2 meters for every column, with 10-meter cells. On a
    # perfect plane, slope should be the same everywhere and we can
    # compute it by hand: arctan(rise/run) = arctan(2/10).
    cell_size_m = 10.0
    step_m = 2.0
    rows, cols = 10, 10
    dem = np.array([[c * step_m for c in range(cols)] for _ in range(rows)], dtype=float)

    slope = slope_degrees(dem, cell_size_m)
    expected = np.degrees(np.arctan(step_m / cell_size_m))

    # Only check interior cells -- the docstring in hydrology.py explains
    # why border cells on a padded array aren't a fair test.
    interior = slope[1:-1, 1:-1]
    assert np.allclose(interior, expected, atol=1e-6)


def test_flow_direction_points_downhill_on_tilted_plane():
    # Same tilted plane: elevation only increases with column, so water
    # should flow due west (toward lower columns) everywhere.
    cell_size_m = 10.0
    step_m = 2.0
    rows, cols = 10, 10
    dem = np.array([[c * step_m for c in range(cols)] for _ in range(rows)], dtype=float)

    flow_to, is_sink = flow_direction_d8(dem, cell_size_m)

    for r in range(1, rows - 1):
        for c in range(1, cols - 1):
            assert not is_sink[r, c]
            assert flow_to[r, c] == (0, -1)  # due west


def test_flow_direction_flags_an_isolated_pit_as_a_sink():
    # A flat 5x5 plain at elevation 100m, except one cell in the middle
    # that's artificially 10m lower than every one of its neighbors --
    # a classic single-cell DEM noise pit. Water reaching that cell has
    # nowhere lower to go, so it must be flagged as a sink.
    dem = np.full((5, 5), 100.0)
    dem[2, 2] = 90.0

    _, is_sink = flow_direction_d8(dem, cell_size_m=10.0)

    assert is_sink[2, 2]


def test_fill_single_cell_pits_raises_the_pit_to_its_lowest_neighbor():
    dem = np.full((5, 5), 100.0)
    dem[2, 2] = 90.0

    filled = fill_single_cell_pits(dem)

    # The pit is gone -- raised to match its (flat, 100m) surroundings.
    assert filled[2, 2] == 100.0
    # Everything else is untouched.
    untouched = filled.copy()
    untouched[2, 2] = 90.0
    assert np.array_equal(untouched, dem)

def test_flow_accumulation_on_tilted_plane():
    # Same tilted plane as the flow-direction test: every cell flows due
    # west in a straight line along its own row, with no mixing between
    # rows. That makes the answer hand-countable: everything in columns
    # c+1..cols-1 of a row eventually passes through column c on its way
    # to the western edge, plus the cell itself. So accumulation at
    # column c should be exactly (cols - c), for every row.
    cell_size_m = 10.0
    step_m = 2.0
    rows, cols = 10, 10
    dem = np.array([[c * step_m for c in range(cols)] for _ in range(rows)], dtype=float)

    accumulation = flow_accumulation(dem, cell_size_m)

    for r in range(rows):
        for c in range(cols):
            assert accumulation[r, c] == cols - c, f"row {r}, col {c}"

def test_topographic_wetness_index_on_tilted_plane():
    # Same tilted plane again. On interior cells we already know both
    # ingredients exactly: slope is the same everywhere (arctan(2/10)),
    # and accumulation at column c is (cols - c). That lets us compute
    # the expected TWI by hand, the same formula the function uses, and
    # check the function reproduces it -- this isn't testing "does the
    # formula match itself" trivially, it's testing that accumulation
    # and slope get wired together correctly and that units line up.
    cell_size_m = 10.0
    step_m = 2.0
    rows, cols = 10, 10
    dem = np.array([[c * step_m for c in range(cols)] for _ in range(rows)], dtype=float)

    twi = topographic_wetness_index(dem, cell_size_m)
    slope_rad = np.arctan(step_m / cell_size_m)
    tan_slope = np.tan(slope_rad)

    for r in range(1, rows - 1):
        for c in range(1, cols - 1):
            accumulation = cols - c
            expected = np.log((accumulation * cell_size_m) / tan_slope)
            assert abs(twi[r, c] - expected) < 1e-6, f"row {r}, col {c}"


def test_topographic_wetness_index_is_higher_on_flatter_more_drained_cells():
    # Sanity check with real meaning, not just arithmetic: take a bowl
    # shape where the center is flat and low (lots of upstream area,
    # nearly flat -- a good pond site) versus a steep rim cell with
    # little upstream area. TWI at the flat, well-drained center must
    # be higher than at the steep, barely-drained rim.
    rows, cols = 9, 9
    dem = np.zeros((rows, cols))
    center = rows // 2
    for r in range(rows):
        for c in range(cols):
            dist = max(abs(r - center), abs(c - center))
            dem[r, c] = dist * 5.0  # steep-sided bowl, flat 1-cell floor

    twi = topographic_wetness_index(dem, cell_size_m=10.0)

    assert twi[center, center] > twi[1, 1]
