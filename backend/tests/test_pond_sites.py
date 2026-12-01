import numpy as np

from app.pond_sites import find_top_pond_sites


def test_top_site_is_the_flat_well_drained_bowl_center():
    # Same bowl shape as the TWI test: steep-sided, flat 1-cell floor
    # at the center. The center is the obviously-best pond site -- lots
    # of upstream drainage, nowhere left to flow -- so it must rank #1.
    rows, cols = 9, 9
    dem = np.zeros((rows, cols))
    center = rows // 2
    for r in range(rows):
        for c in range(cols):
            dist = max(abs(r - center), abs(c - center))
            dem[r, c] = dist * 5.0

    candidates = find_top_pond_sites(dem, cell_size_m=10.0, top_n=3)

    assert candidates[0]["row"] == center
    assert candidates[0]["col"] == center
    # Ranking must actually be sorted, highest TWI first.
    for a, b in zip(candidates, candidates[1:]):
        assert a["twi"] >= b["twi"]


def test_candidates_are_spatially_separated():
    rows, cols = 12, 12
    dem = np.zeros((rows, cols))
    center = rows // 2
    for r in range(rows):
        for c in range(cols):
            dist = max(abs(r - center), abs(c - center))
            dem[r, c] = dist * 5.0

    candidates = find_top_pond_sites(dem, cell_size_m=10.0, top_n=5)

    for i, a in enumerate(candidates):
        for b in candidates[i + 1:]:
            assert abs(a["row"] - b["row"]) >= 2 or abs(a["col"] - b["col"]) >= 2


def test_returns_requested_number_of_candidates_when_available():
    rows, cols = 15, 15
    dem = np.array([[(r + c) * 3.0 for c in range(cols)] for r in range(rows)])

    candidates = find_top_pond_sites(dem, cell_size_m=10.0, top_n=5)

    assert len(candidates) == 5
