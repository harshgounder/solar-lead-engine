"""The one sizing rule for installed photovoltaic capacity.

This is the seed of ``core/yield.py`` named in ARCHITECTURE.md. That name is
a Python keyword (``yield``), so the file cannot be imported under it and it
stays here as ``core/sizing.py``. Every path that turns a roof area into a
capacity must come through here, so the factor of 2 that once sat between the
ingest path and the discovery path cannot return.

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

# D4. Default share of a gross roof that can carry modules. Setbacks,
# walkways, plant and shading are excluded. The value is per segment and this
# is its one home; building_engine and the ingest path both read it. Both are
# ASSUMPTION and no source is named.
USABLE_FRACTION_RESIDENTIAL = 0.70
USABLE_FRACTION_CI = 0.80

# Kept as the non-residential default so callers that pass no segment do not
# change behaviour.
USABLE_FRACTION = USABLE_FRACTION_CI

# D3. Last-resort specific yield, used only when the resource provider returns
# nothing at all. It is never the planning value; the provider's computed
# value is.
FALLBACK_SPECIFIC_YIELD_KWH_PER_KW = 1450.0


def usable_fraction(segment: str) -> float:
    """Usable roof fraction for a segment. Units: a ratio in (0, 1].

    Residential roofs carry more small obstructions per square metre than a
    commercial or industrial shed, so the fraction is lower.
    """
    return (
        USABLE_FRACTION_RESIDENTIAL
        if (segment or "").lower() == "residential"
        else USABLE_FRACTION_CI
    )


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


def annual_generation_kwh(
    installed_kw: float,
    specific_yield_kwh_per_kw: float,
    shading_loss_pct: float,
) -> float:
    """Annual generation in kilowatt-hours per year.

    ``installed_kw`` is DC capacity in kWp, ``specific_yield_kwh_per_kw`` is
    the resource yield in kWh per kWp per year, and ``shading_loss_pct`` is
    the annual shading derate in percent. This is the one generation rule the
    ingest path and the conversation both call.
    """
    return (
        installed_kw
        * specific_yield_kwh_per_kw
        * (1.0 - shading_loss_pct / 100.0)
    )


# W5. The one target area for coverage work: EPIP-Sitapura, Jaipur. The centre
# and radius are chosen by evidence, not preference. EPIP-Sitapura carries the
# only directly published industrial enumeration in Jaipur -- 3,281 allotted
# RIICO plots, the first entry in core/limits.CLUSTERS -- and the cadastral
# portals (Apna Khata, Urban GIS) and the JDA plan system all cover it. One
# constant in one home. Nothing reads it yet; the later coverage brief does.
TARGET_AREA = {
    "latitude": 26.7833,
    "longitude": 75.8667,
    "radius_m": 5000.0,
}
