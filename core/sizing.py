"""The one sizing rule for installed photovoltaic capacity.

This is the seed of ``core/yield.py`` named in ARCHITECTURE.md, and it is the
single home of the power density that settles defect d7. Every path that turns a
roof area into a capacity must come through here, so the factor of 2 that once
sat between the ingest path and the discovery path cannot return.

Units travel with every name: square metres in, kilowatts-peak out.
"""

# The rule: installed DC capacity per square metre of usable roof, in watts.
# 200 W per square metre. A current mainstream module is 545 Wp over 2.58
# square metres, which is 211 W per square metre, so 200 is the round rule the
# module supports and 100 (roof area divided by 10) is wrong.
WATTS_PER_M2 = 200.0

# The module the rule describes, kept here so the rule and the module can be
# checked against each other.
MODULE_WP = 545.0
MODULE_M2 = 2.58

# Default share of a gross roof that can carry modules. Setbacks, walkways,
# plant and shading are excluded.
USABLE_FRACTION = 0.80


def capacity_kw(usable_m2: float) -> float:
    """Installed capacity in kilowatts-peak for a usable roof area.

    ``usable_m2`` is usable roof area in square metres. Returns DC capacity in
    kWp at ``WATTS_PER_M2`` (200 W per square metre). This is THE one sizing
    rule.
    """
    return usable_m2 * WATTS_PER_M2 / 1000.0


def usable_area_m2(gross_m2: float, fraction: float = USABLE_FRACTION) -> float:
    """Usable roof area in square metres from a gross roof area.

    ``gross_m2`` is gross roof area in square metres and ``fraction`` is the
    share available to modules. Returns usable area in square metres.
    """
    return gross_m2 * fraction
