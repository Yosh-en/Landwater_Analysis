import pytest

from app.runoff import curve_number, potential_retention_mm, direct_runoff_mm


def test_curve_number_lookup_matches_published_table():
    # Straight from the standard SCS/NRCS table: fallow bare soil on a
    # hydrologic group B soil is CN 86.
    assert curve_number("fallow", "bare_soil", "B") == 86
    assert curve_number("row_crops", "poor", "D") == 91


def test_curve_number_rejects_unknown_combination():
    with pytest.raises(ValueError):
        curve_number("skyscraper", "poor", "B")
    with pytest.raises(ValueError):
        curve_number("fallow", "bare_soil", "Z")


def test_direct_runoff_matches_hand_calculation():
    # CN=80, P=100mm, worked by hand:
    #   S  = 25400/80 - 254 = 63.5mm
    #   Ia = 0.2 * 63.5 = 12.7mm
    #   Q  = (100 - 12.7)^2 / (100 + 0.8*63.5) = 7621.29 / 150.8 = 50.54mm
    cn = 80
    rainfall_mm = 100
    runoff = direct_runoff_mm(rainfall_mm, cn)
    assert runoff == pytest.approx(50.54, abs=0.01)


def test_direct_runoff_is_zero_below_initial_abstraction():
    # Same CN=80 soil (Ia = 12.7mm): a small drizzle below that
    # threshold produces no runoff at all -- it all gets absorbed.
    cn = 80
    assert direct_runoff_mm(5, cn) == 0.0


def test_direct_runoff_increases_with_rainfall():
    cn = 80
    assert direct_runoff_mm(150, cn) > direct_runoff_mm(50, cn)


def test_direct_runoff_increases_with_curve_number():
    # A higher CN (less permeable soil / poorer cover) must produce
    # MORE runoff for the same rainfall.
    rainfall_mm = 100
    assert direct_runoff_mm(rainfall_mm, 90) > direct_runoff_mm(rainfall_mm, 70)
