"""
SCS Curve Number (SCS-CN) method for estimating direct runoff from a
rainfall event. This is the standard USDA NRCS method (originally from
the National Engineering Handbook / TR-55), not something invented for
this project -- every CN value here is a published, independently
checkable table entry, and the runoff formula itself is the textbook
SCS-CN equation.

Soil "hydrologic soil groups" (A, B, C, D) rank soils by how fast water
infiltrates: A drains fastest (sandy), D drains slowest (clay-heavy,
compacted, or shallow-to-bedrock). A higher Curve Number means more of
a rainfall event becomes runoff rather than soaking in.
"""

# Representative Curve Numbers for Antecedent Moisture Condition II
# (average conditions), from the standard SCS/NRCS tables for the land
# uses relevant to rainfed farmland. "poor"/"good" refers to hydrologic
# condition (how much the land cover slows and spreads runoff) --
# "poor" is sparse cover/no conservation practices, which is the
# realistic default for a smallholder rainfed farm without soil and
# water conservation measures in place.
CN_TABLE = {
    ("fallow", "bare_soil"): {"A": 77, "B": 86, "C": 91, "D": 94},
    ("row_crops", "poor"): {"A": 72, "B": 81, "C": 88, "D": 91},
    ("row_crops", "good"): {"A": 67, "B": 78, "C": 85, "D": 89},
    ("pasture", "poor"): {"A": 68, "B": 79, "C": 86, "D": 89},
    ("pasture", "good"): {"A": 39, "B": 61, "C": 74, "D": 80},
}


def curve_number(land_use: str, condition: str, hydrologic_soil_group: str) -> int:
    """
    Look up a standard Curve Number. Raises a clear error for any
    combination we don't have a table entry for, rather than silently
    guessing a value.
    """
    key = (land_use, condition)
    if key not in CN_TABLE:
        raise ValueError(
            f"No CN table entry for land_use={land_use!r}, condition={condition!r}. "
            f"Known combinations: {sorted(CN_TABLE.keys())}"
        )
    group = hydrologic_soil_group.upper()
    if group not in CN_TABLE[key]:
        raise ValueError(f"Unknown hydrologic soil group {hydrologic_soil_group!r}, expected A/B/C/D")
    return CN_TABLE[key][group]


def potential_retention_mm(cn: float) -> float:
    """S, the soil's potential maximum retention after runoff begins, in mm."""
    return 25400 / cn - 254


def direct_runoff_mm(rainfall_mm: float, cn: float) -> float:
    """
    The standard SCS-CN direct runoff equation:
        Q = (P - 0.2S)^2 / (P + 0.8S)   when P > 0.2S
        Q = 0                            otherwise

    0.2S is the "initial abstraction" -- the first bit of rain that's
    absorbed by interception, surface ponding and infiltration before
    any runoff starts at all. Below that threshold, nothing runs off.
    """
    s = potential_retention_mm(cn)
    initial_abstraction = 0.2 * s

    if rainfall_mm <= initial_abstraction:
        return 0.0

    return (rainfall_mm - initial_abstraction) ** 2 / (rainfall_mm + 0.8 * s)
