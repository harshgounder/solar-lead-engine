from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pvlib
import requests
from shapely.affinity import translate
from shapely.strtree import STRtree

# BRIEF 0008. The derate stack.
#
# One flat 0.86 used to carry every loss at once: temperature, soiling,
# inverter efficiency and clipping, availability, wiring and mismatch. A flat
# ratio is not wrong so much as unfalsifiable: no single term can be examined,
# cited or corrected. This is the named replacement. Each term carries its
# value, its unit, its source and its confidence, generation is the product of
# the terms, and the record says which terms applied and which did not.
#
# The flat ratio survives in exactly one role: the explicit fallback when a
# modelled term cannot be evaluated. The record then says a fallback was used
# and names the terms that were missing.
PERFORMANCE_RATIO = 0.86

# SOURCED: the module datasheet coefficient the hazard research pinned:
# minus 0.36 percent of module power per degree C of cell temperature.
TEMPERATURE_COEFFICIENT_PER_C = -0.0036

# ASSUMPTION: nominal operating cell temperature, degrees C.
NOCT_C = 45.0
NOCT_REFERENCE_IRRADIANCE_W_M2 = 800.0
STC_CELL_TEMPERATURE_C = 25.0

# ASSUMPTION: inverter conversion efficiency. No sourced figure exists.
INVERTER_EFFICIENCY = 0.97

# ASSUMPTION: DC wiring loss and module mismatch loss. The flat 0.86 bundled
# both; the named stack had neither, so the product was optimistic by the
# standard 1 to 2 percent each. No sourced figure exists for this site, so
# both are labelled ASSUMPTION rather than cited.
WIRING_LOSS = 0.98
MISMATCH_LOSS = 0.98

# ASSUMPTION: design DC to AC ratio, and the ratio above which clipping
# applies. Clipping is computed, not invented: the loss is the share of the
# representative plane-of-array energy above the irradiance at which the array
# reaches the inverter's AC rating, 1000 / ratio W per square metre.
DC_AC_RATIO_ASSUMED = 1.25
CLIPPING_THRESHOLD_DC_AC = 1.2

# AGEING. One home for the annual degradation. core/placement.py and
# core/economics.py both import it from here.
AGEING_PER_YEAR = 0.005
SYSTEM_LIFETIME_YEARS = 25

# ERA5. SOURCED: Open-Meteo archive of ERA5, monthly mean of the hourly 2 m
# air temperature over 09:00 to 17:00 IST, averaged over 2023 and 2024 for
# Jaipur. This is the baked offline table; the live path fetches the same
# series. It is data, not an invented coefficient.
ERA5_MONTHLY_DAYTIME_AMBIENT_C = [
    18.14, 23.85, 28.34, 33.74, 37.93, 35.62,
    31.75, 30.23, 30.65, 31.46, 26.45, 20.52,
]
ERA5_AMBIENT_SOURCE = (
    "ERA5 via Open-Meteo archive API, monthly mean 2 m air temperature "
    "09:00 to 17:00 IST, Jaipur"
)
ERA5_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

# The offline table serves this box around Jaipur. Outside it, and with no
# live ERA5 data, the temperature term falls back rather than inventing an
# ambient. The box is deliberately tight: a Jaipur climatology is not a
# national one.
JAIPUR_BBOX = (26.0, 28.0, 74.5, 77.5)

_NOT_MODELLED = (
    (
        "soiling",
        "no Jaipur soiling rate or dust magnitude was found; three research "
        "runs returned NOT FOUND. The Rajasthan soil moisture and "
        "evapotranspiration series from data.gov.in are the closest free "
        "proxies and are not parsed here, so this term is 1.0 and the "
        "generation number assumes clean panels",
    ),
    (
        "hail",
        "no hail frequency or module hail damage dataset is in the corpus, so "
        "a hailstorm is not priced and the term is 1.0",
    ),
    (
        "canopy",
        "tree canopy is not in the corpus at all; no source exists for the "
        "growth curve or the shading it casts, so the term is 1.0",
    ),
)


# ---- merged from backend/app/engines/solar_engine.py ----
def representative_times(
    latitude: float,
    longitude: float
):

    rows = []

    for month in range(1, 13):

        times = pd.date_range(
            f"2026-{month:02d}-15 06:00",
            f"2026-{month:02d}-15 18:00",
            freq="60min",
            tz="Asia/Kolkata"
        )

        rows.extend(
            times.tolist()
        )

    times = pd.DatetimeIndex(rows)

    location = pvlib.location.Location(
        latitude,
        longitude,
        tz="Asia/Kolkata"
    )

    solar_position = (
        location
        .get_solarposition(times)
    )

    clearsky = (
        location
        .get_clearsky(
            times,
            model="ineichen"
        )
    )

    return (
        times,
        solar_position,
        clearsky
    )


def plane_of_array(
    tilt,
    azimuth,
    solar_position,
    clearsky
):

    irradiance = (
        pvlib.irradiance
        .get_total_irradiance(
            surface_tilt=tilt,
            surface_azimuth=azimuth,
            dni=clearsky["dni"],
            ghi=clearsky["ghi"],
            dhi=clearsky["dhi"],
            solar_zenith=(
                solar_position[
                    "apparent_zenith"
                ]
            ),
            solar_azimuth=(
                solar_position["azimuth"]
            )
        )
    )

    return (
        irradiance["poa_global"].clip(
            lower=0
        ),
        irradiance["poa_direct"].clip(
            lower=0
        ),
        irradiance["poa_diffuse"].clip(
            lower=0
        )
    )


def optimize_panel_angle(
    solar_position,
    clearsky
):

    best = None

    for tilt in range(10, 41, 5):

        for azimuth in range(
            135,
            226,
            15
        ):

            poa, _, _ = (
                plane_of_array(
                    tilt,
                    azimuth,
                    solar_position,
                    clearsky
                )
            )

            energy = float(
                poa.sum()
            )

            if (
                best is None
                or energy > best["energy"]
            ):
                best = {
                    "energy": energy,
                    "tilt_deg": float(tilt),
                    "azimuth_deg": float(
                        azimuth
                    )
                }

    return best


def shadow_vector(
    sun_azimuth,
    sun_elevation,
    blocker_height,
    target_height
):

    height_difference = (
        blocker_height
        - target_height
    )

    if height_difference <= 0:
        return None

    if sun_elevation <= 2:
        return None

    length = (
        height_difference
        / math.tan(
            math.radians(
                sun_elevation
            )
        )
    )

    azimuth = math.radians(
        sun_azimuth
    )

    return (
        -math.sin(azimuth) * length,
        -math.cos(azimuth) * length
    )


def calculate_shadow_loss(
    target_index,
    buildings,
    tree,
    geometries,
    heights,
    solar_position,
    direct_poa,
    diffuse_poa
):

    target = buildings.iloc[
        target_index
    ]

    target_geometry = (
        target.geometry
    )

    target_height = float(
        target.height_m
    )

    target_area = max(
        float(
            target_geometry.area
        ),
        0.01
    )

    candidate_indices = [
        int(index)
        for index in tree.query(
            target_geometry.buffer(250)
        )
        if int(index) != target_index
        and heights[int(index)]
        > target_height
    ]

    monthly_days = np.array(
        [
            31, 28, 31, 30,
            31, 30, 31, 31,
            30, 31, 30, 31
        ],
        dtype=float
    )

    effective_values = []
    baseline_values = []
    direct_hours = 0

    for index in range(
        len(solar_position)
    ):

        elevation = float(
            solar_position.iloc[
                index
            ]["apparent_elevation"]
        )

        azimuth = float(
            solar_position.iloc[
                index
            ]["azimuth"]
        )

        if elevation < 2:
            continue

        shadow_union = None

        for blocker_index in (
            candidate_indices[:80]
        ):

            vector = shadow_vector(
                azimuth,
                elevation,
                heights[
                    blocker_index
                ],
                target_height
            )

            if vector is None:
                continue

            shadow = translate(
                geometries[
                    blocker_index
                ],
                xoff=vector[0],
                yoff=vector[1]
            )

            intersection = (
                shadow
                .intersection(
                    target_geometry
                )
            )

            if intersection.is_empty:
                continue

            if shadow_union is None:
                shadow_union = (
                    intersection
                )
            else:
                shadow_union = (
                    shadow_union.union(
                        intersection
                    )
                )

        if shadow_union is None:
            shadow_fraction = 0.0
        else:
            shadow_fraction = min(
                1.0,
                max(
                    0.0,
                    shadow_union.area
                    / target_area
                )
            )

        direct = float(
            direct_poa.iloc[index]
        )

        diffuse = float(
            diffuse_poa.iloc[index]
        )

        baseline = (
            direct + diffuse
        )

        effective = (
            direct
            * (1 - shadow_fraction)
            + diffuse
        )

        if shadow_fraction < 0.01:
            direct_hours += 1

        effective_values.append(
            effective
        )

        baseline_values.append(
            baseline
        )

    if not effective_values:
        return {
            "annual_irradiation_kwh_m2": 0.0,
            "annual_shading_loss_pct": 0.0,
            "direct_sun_hours_year": 0.0
        }

    months = []

    for timestamp in solar_position.index:
        if timestamp.hour >= 6:
            months.append(
                timestamp.month
            )

    effective_array = np.array(
        effective_values
    )

    baseline_array = np.array(
        baseline_values
    )

    if len(months) != len(
        effective_array
    ):
        months = [
            6
        ] * len(effective_array)

    weights = np.array(
        [
            monthly_days[
                month - 1
            ]
            for month in months
        ]
    )

    effective_annual = (
        np.sum(
            effective_array
            * weights
        )
        / 1000.0
    )

    baseline_annual = (
        np.sum(
            baseline_array
            * weights
        )
        / 1000.0
    )

    shading_loss = max(
        0.0,
        (
            1
            - effective_annual
            / max(
                baseline_annual,
                1e-9
            )
        )
        * 100
    )

    direct_hours_year = (
        direct_hours
        * 365
        / 12
    )

    return {
        "annual_irradiation_kwh_m2":
            float(effective_annual),
        "annual_shading_loss_pct":
            float(shading_loss),
        "direct_sun_hours_year":
            float(direct_hours_year)
    }


# ---------------------------------------------------------------------------
# THE DERATE STACK. Terms, each with value, unit, source and confidence.
# ---------------------------------------------------------------------------

def cell_temperature_c(ambient_c, poa_w_m2, noct_c=None):
    """Cell temperature from ambient and plane-of-array irradiance.

    Tcell = Tamb + ((NOCT - 20) / 800) * G. Units: ambient_c in degrees C,
    poa_w_m2 in watts per square metre, result in degrees C. NOCT resolves at
    call time so a changed constant is honoured.
    """
    if noct_c is None:
        noct_c = NOCT_C
    return (
        float(ambient_c)
        + ((float(noct_c) - 20.0) / NOCT_REFERENCE_IRRADIANCE_W_M2)
        * float(poa_w_m2)
    )


def temperature_factor(cell_temp_c):
    """Module power factor at a cell temperature, relative to STC.

    The cited coefficient is minus 0.36 percent per degree C, so the factor is
    1 + coefficient * (Tcell - 25). Units: cell_temp_c in degrees C, result a
    ratio.
    """
    return (
        1.0
        + TEMPERATURE_COEFFICIENT_PER_C
        * (float(cell_temp_c) - STC_CELL_TEMPERATURE_C)
    )


def availability_factor(saidi_hours_per_customer_year):
    """Availability from the reliability source's SAIDI.

    Availability = 1 - SAIDI / 8760. Units: outage hours per customer per year
    in, a ratio out. Returns None when the source carries no SAIDI, which makes
    the term fall back rather than assume a value.
    """
    if saidi_hours_per_customer_year is None:
        return None
    return max(0.0, 1.0 - float(saidi_hours_per_customer_year) / 8760.0)


def clipping_factor(
    poa_profile,
    weights,
    dc_ac_ratio=None,
    threshold=None,
):
    """Clipping loss from the DC to AC ratio and the irradiance profile.

    DC power is taken proportional to plane-of-array irradiance with STC at
    1000 W per square metre, so the array reaches the inverter's AC rating at
    1000 / ratio W per square metre. Above that the inverter clips. The loss is
    the clipped share of the profile energy. Returns (factor, bit, loss). The
    ratio and threshold resolve at call time so a changed constant is
    honoured.
    """
    if dc_ac_ratio is None:
        dc_ac_ratio = DC_AC_RATIO_ASSUMED
    if threshold is None:
        threshold = CLIPPING_THRESHOLD_DC_AC

    ratio = float(dc_ac_ratio)
    if ratio <= float(threshold):
        return 1.0, False, 0.0

    g_clip = 1000.0 / ratio
    total = 0.0
    clipped = 0.0
    for g, w in zip(poa_profile, weights):
        g = float(g)
        w = float(w)
        total += g * w
        if g > g_clip:
            clipped += (g - g_clip) * w

    if total <= 0.0:
        return 1.0, False, 0.0

    loss = clipped / total
    return 1.0 - loss, True, loss


def _term(name, value, unit, source, confidence, modelled, note=""):
    return {
        "name": name,
        "value": None if value is None else float(value),
        "unit": unit,
        "source": source,
        "confidence": float(confidence),
        "modelled": bool(modelled),
        "note": note,
    }


def build_derate_stack(
    *,
    poa_profile=None,
    ambient_profile=None,
    weights=None,
    availability_value=None,
    availability_source=None,
    availability_confidence=None,
    ambient_source=None,
    ambient_confidence=None,
    dc_ac_ratio=None,
    year=1,
):
    """Assemble the derate stack and its per-term evidence.

    The stack is the product of the terms that can be modelled. The declared
    NOT-modelled terms carry 1.0 and are named so the record never silently
    assumes clean panels or no hail. If a modelled term cannot be evaluated,
    the stack returns the flat PERFORMANCE_RATIO as an explicit fallback and
    names the term that fell back.
    """
    if dc_ac_ratio is None:
        dc_ac_ratio = DC_AC_RATIO_ASSUMED
    evidence = {}
    applied = []
    fallbacks = []

    # 1. TEMPERATURE. Modelled with a cited coefficient, the NOCT relation and
    # ERA5 ambient.
    temperature_value = None
    temperature_note = ""
    if (
        poa_profile is not None
        and ambient_profile is not None
        and weights is not None
        and len(poa_profile) > 0
    ):
        total = 0.0
        weighted_energy = 0.0
        weighted_cell = 0.0
        for g, ambient, w in zip(poa_profile, ambient_profile, weights):
            g = float(g)
            ambient = float(ambient)
            w = float(w)
            cell = cell_temperature_c(ambient, g)
            weighted_energy += temperature_factor(cell) * g * w
            weighted_cell += cell * g * w
            total += g * w
        if total > 0.0:
            temperature_value = weighted_energy / total
            temperature_note = (
                "energy-weighted cell temperature %.1f C, from the NOCT "
                "relation and %s"
                % (weighted_cell / total, ambient_source or "ambient")
            )

    if temperature_value is not None:
        evidence["temperature"] = _term(
            "temperature",
            temperature_value,
            "ratio",
            "module datasheet coefficient -0.0036 per C; NOCT 45 C "
            "ASSUMPTION; ambient " + str(ambient_source),
            ambient_confidence if ambient_confidence is not None else 0.5,
            True,
            temperature_note,
        )
        applied.append("temperature")
    else:
        evidence["temperature"] = _term(
            "temperature",
            None,
            "ratio",
            "not evaluated: ambient or plane-of-array irradiation missing",
            0.0,
            False,
            "fell back to the flat performance ratio",
        )
        fallbacks.append("temperature")

    # 2. SOILING, 3. HAIL and 4. CANOPY. Declared NOT modelled. Value 1.0 and
    # the reason is on the record, never omitted.
    not_modelled = []
    for name, reason in _NOT_MODELLED:
        evidence[name] = _term(
            name,
            1.0,
            "ratio",
            "NOT MODELLED: " + reason,
            0.0,
            False,
            reason,
        )
        not_modelled.append(name)

    # 5. AGEING. One home for 0.005 per year, now a term in the stack.
    age_value = (1.0 - AGEING_PER_YEAR) ** (max(1, int(year)) - 1)
    evidence["ageing"] = _term(
        "ageing",
        age_value,
        "ratio",
        "ASSUMPTION: %.4f per year" % AGEING_PER_YEAR,
        0.9,
        True,
        "year %d of %d" % (max(1, int(year)), SYSTEM_LIFETIME_YEARS),
    )
    applied.append("ageing")

    # 6. INVERTER. Efficiency, a labelled ASSUMPTION.
    evidence["inverter_efficiency"] = _term(
        "inverter_efficiency",
        INVERTER_EFFICIENCY,
        "ratio",
        "ASSUMPTION",
        0.5,
        True,
        "inverter conversion efficiency",
    )
    applied.append("inverter_efficiency")

    # 7. WIRING and 8. MISMATCH. The flat 0.86 bundled both; the named stack
    # had neither, so the product was optimistic by the standard 1 to 2
    # percent each. Neither has a sourced figure for this site, so both are
    # labelled ASSUMPTION and carry a low confidence rather than a citation.
    evidence["wiring"] = _term(
        "wiring",
        WIRING_LOSS,
        "ratio",
        "ASSUMPTION: 2 percent DC cabling loss",
        0.4,
        True,
        "the flat 0.86 bundled wiring loss; added back as a labelled assumption",
    )
    applied.append("wiring")
    evidence["mismatch"] = _term(
        "mismatch",
        MISMATCH_LOSS,
        "ratio",
        "ASSUMPTION: 2 percent module mismatch loss",
        0.4,
        True,
        "the flat 0.86 bundled mismatch loss; added back as a labelled assumption",
    )
    applied.append("mismatch")

    # 9. CLIPPING. Applies only when the DC to AC ratio exceeds the labelled
    # threshold; the record says whether it bit.
    if poa_profile is not None and weights is not None and len(poa_profile) > 0:
        clip_value, clipped, clip_loss = clipping_factor(
            poa_profile, weights, dc_ac_ratio
        )
        evidence["clipping"] = _term(
            "clipping",
            clip_value,
            "ratio",
            "ASSUMPTION: DC/AC %.2f, clipping above %.2f"
            % (float(dc_ac_ratio), CLIPPING_THRESHOLD_DC_AC),
            0.4,
            True,
            "clipping %s, clipped energy share %.4f"
            % ("bit" if clipped else "did not bite", clip_loss),
        )
        applied.append("clipping")
    else:
        evidence["clipping"] = _term(
            "clipping",
            None,
            "ratio",
            "not evaluated: plane-of-array profile missing",
            0.0,
            False,
            "fell back to the flat performance ratio",
        )
        fallbacks.append("clipping")

    # 8. AVAILABILITY. Read from the reliability source, never a constant.
    if availability_value is not None:
        evidence["availability"] = _term(
            "availability",
            availability_value,
            "ratio",
            str(availability_source or "data/reliability.json"),
            availability_confidence
            if availability_confidence is not None
            else 0.3,
            True,
            "availability = 1 - SAIDI / 8760 from the reliability source",
        )
        applied.append("availability")
    else:
        evidence["availability"] = _term(
            "availability",
            None,
            "ratio",
            "not evaluated: reliability source carries no SAIDI",
            0.0,
            False,
            "fell back to the flat performance ratio",
        )
        fallbacks.append("availability")

    if fallbacks:
        value = PERFORMANCE_RATIO
    else:
        value = 1.0
        for name in applied:
            value *= evidence[name]["value"]

    return {
        "value": float(value),
        "unit": "ratio",
        "used_fallback": bool(fallbacks),
        "applied": applied,
        "not_modelled": not_modelled,
        "fallbacks": fallbacks,
        "evidence": evidence,
    }


_AMBIENT_CACHE: dict = {}
_RELIABILITY_CACHE: dict | None = None


def _within_jaipur(latitude, longitude):
    lat_min, lat_max, lon_min, lon_max = JAIPUR_BBOX
    return (
        lat_min <= float(latitude) <= lat_max
        and lon_min <= float(longitude) <= lon_max
    )


def _fetch_era5_monthly_ambient(latitude, longitude, timeout=20):
    """Live ERA5 monthly daytime ambient, in degrees C, or None.

    Two full calendar years are averaged so each monthly value is a
    climatology, not one season. Only 09:00 to 17:00 samples are used because
    that is the window whose cell temperature the derate needs.
    """
    import datetime

    end_year = datetime.date.today().year - 1
    start_year = end_year - 1
    response = requests.get(
        ERA5_ARCHIVE_URL,
        params={
            "latitude": latitude,
            "longitude": longitude,
            "start_date": "%d-01-01" % start_year,
            "end_date": "%d-12-31" % end_year,
            "hourly": "temperature_2m",
            "timezone": "Asia/Kolkata",
        },
        timeout=timeout,
    )
    response.raise_for_status()
    hourly = response.json().get("hourly", {})
    stamps = hourly.get("time", [])
    values = hourly.get("temperature_2m", [])
    buckets = {month: [] for month in range(1, 13)}
    for stamp, value in zip(stamps, values):
        if value is None:
            continue
        month = int(stamp[5:7])
        hour = int(stamp[11:13])
        if 9 <= hour <= 17:
            buckets[month].append(float(value))
    if any(not buckets[month] for month in range(1, 13)):
        return None
    return [sum(buckets[m]) / len(buckets[m]) for m in range(1, 13)]


def era5_monthly_ambient_c(latitude, longitude, data_mode="real"):
    """Monthly daytime ambient in degrees C, with its source and confidence.

    The live ERA5 archive is tried in real mode. Offline, and on any network
    failure, the baked Jaipur ERA5 table serves the Jaipur box. Anywhere else
    with no live data returns None, so the temperature term falls back rather
    than invent an ambient.
    """
    key = (round(float(latitude), 3), round(float(longitude), 3), data_mode)
    if key in _AMBIENT_CACHE:
        return _AMBIENT_CACHE[key]

    result = None
    if data_mode != "offline":
        try:
            monthly = _fetch_era5_monthly_ambient(latitude, longitude)
            if monthly is not None:
                result = (
                    monthly,
                    ERA5_AMBIENT_SOURCE + ", live fetch",
                    0.7,
                )
        except Exception:
            result = None

    if result is None and _within_jaipur(latitude, longitude):
        result = (list(ERA5_MONTHLY_DAYTIME_AMBIENT_C), ERA5_AMBIENT_SOURCE, 0.6)

    _AMBIENT_CACHE[key] = result
    return result


def reliability_default_profile():
    """The default reliability profile from data/reliability.json.

    One home for the availability source. The output carries the source and
    confidence fields the derate evidence records.
    """
    global _RELIABILITY_CACHE
    if _RELIABILITY_CACHE is None:
        path = Path(__file__).resolve().parents[1] / "data" / "reliability.json"
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            document = {}
        profile = document.get("default", {})
        if not profile:
            profile = {
                "saidi_hours_per_customer_year": 12,
                "source": "configured_default",
                "confidence": 0.3,
            }
        _RELIABILITY_CACHE = profile
    return _RELIABILITY_CACHE


_SITE_DERATE_CACHE: dict = {}


def site_derate_stack(
    latitude,
    longitude,
    data_mode="offline",
    availability_value=None,
    availability_source=None,
    availability_confidence=None,
):
    """The site's derate stack, cached per location and data mode.

    The temperature and clipping terms read the representative plane-of-array
    profile from pvlib clearsky; the availability term reads
    data/reliability.json unless the caller supplies a resolved profile.
    """
    key = (
        round(float(latitude), 3),
        round(float(longitude), 3),
        data_mode,
        None if availability_value is None else round(float(availability_value), 6),
        TEMPERATURE_COEFFICIENT_PER_C,
        NOCT_C,
        INVERTER_EFFICIENCY,
        DC_AC_RATIO_ASSUMED,
        CLIPPING_THRESHOLD_DC_AC,
        AGEING_PER_YEAR,
    )
    if key in _SITE_DERATE_CACHE:
        return _SITE_DERATE_CACHE[key]

    times, solar_position, clearsky = representative_times(latitude, longitude)
    optimum = optimize_panel_angle(solar_position, clearsky)
    poa, _, _ = plane_of_array(
        optimum["tilt_deg"], optimum["azimuth_deg"], solar_position, clearsky
    )

    month_days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    weights = [month_days[timestamp.month - 1] for timestamp in times]

    ambient = era5_monthly_ambient_c(latitude, longitude, data_mode)
    if ambient is not None:
        ambient_monthly, ambient_source, ambient_confidence = ambient
        ambient_profile = [
            ambient_monthly[timestamp.month - 1] for timestamp in times
        ]
    else:
        ambient_source = None
        ambient_confidence = None
        ambient_profile = None

    if availability_value is None:
        profile = reliability_default_profile()
        availability_value = availability_factor(
            profile.get("saidi_hours_per_customer_year")
        )
        availability_source = profile.get("source")
        availability_confidence = profile.get("confidence")

    stack = build_derate_stack(
        poa_profile=list(poa.values),
        ambient_profile=ambient_profile,
        weights=weights,
        availability_value=availability_value,
        availability_source=availability_source,
        availability_confidence=availability_confidence,
        ambient_source=ambient_source,
        ambient_confidence=ambient_confidence,
    )
    stack["site"] = {
        "latitude": float(latitude),
        "longitude": float(longitude),
        "optimal_tilt_deg": optimum["tilt_deg"],
        "optimal_azimuth_deg": optimum["azimuth_deg"],
        "data_mode": data_mode,
    }
    _SITE_DERATE_CACHE[key] = stack
    return stack


def analyze(
    buildings,
    latitude,
    longitude,
    resource,
    detail_top_n=25
):

    (
        times,
        solar_position,
        clearsky
    ) = representative_times(
        latitude,
        longitude
    )

    optimum = optimize_panel_angle(
        solar_position,
        clearsky
    )

    baseline_poa, direct_poa, diffuse_poa = (
        plane_of_array(
            optimum["tilt_deg"],
            optimum["azimuth_deg"],
            solar_position,
            clearsky
        )
    )

    monthly_days = np.array(
        [
            31, 28, 31, 30,
            31, 30, 31, 31,
            30, 31, 30, 31
        ],
        dtype=float
    )

    weights = np.array(
        [
            monthly_days[
                timestamp.month - 1
            ]
            for timestamp in times
        ]
    )

    baseline_annual = float(
        np.sum(
            baseline_poa.values
            * weights
        )
        / 1000
    )

    geometries = list(
        buildings.geometry
    )

    heights = (
        buildings["height_m"]
        .astype(float)
        .tolist()
    )

    tree = STRtree(
        geometries
    )

    detailed_indices = set(
        buildings
        .sort_values(
            "usable_roof_area_m2",
            ascending=False
        )
        .head(detail_top_n)
        .index
        .tolist()
    )

    rows = []

    resource_annual = float(
        resource[
            "annual_irradiation_kwh_m2"
        ]
    )

    resource_ratio = (
        resource_annual
        / max(
            baseline_annual,
            1e-9
        )
    )

    # BRIEF 0008. The product of the derate terms replaces the flat ratio.
    # The resource provider attaches its stack; a bare resource dict (a test
    # fixture, for example) gets the site stack computed here. The stack value
    # is the flat fallback only when a modelled term could not be evaluated.
    derate_block = (
        resource.get("derate") if isinstance(resource, dict) else None
    )
    if not derate_block or not derate_block.get("value"):
        derate_block = site_derate_stack(latitude, longitude, "offline")
    derate_value = float(derate_block["value"])

    for index, building in (
        buildings.iterrows()
    ):

        if index in detailed_indices:

            shadow = calculate_shadow_loss(
                index,
                buildings,
                tree,
                geometries,
                heights,
                solar_position,
                direct_poa,
                diffuse_poa
            )

            effective_annual = (
                shadow[
                    "annual_irradiation_kwh_m2"
                ]
            )

            shading_loss = (
                shadow[
                    "annual_shading_loss_pct"
                ]
            )

            direct_sun_hours = (
                shadow[
                    "direct_sun_hours_year"
                ]
            )

            shadow_method = (
                "representative_geometry"
            )

        else:

            nearby = tree.query(
                building.geometry.buffer(
                    150
                )
            )

            risk = 0.0

            for nearby_index in nearby:

                nearby_index = int(
                    nearby_index
                )

                if nearby_index == index:
                    continue

                distance = (
                    building.geometry
                    .distance(
                        geometries[
                            nearby_index
                        ]
                    )
                )

                if (
                    heights[
                        nearby_index
                    ]
                    > heights[index]
                    and distance < 150
                ):
                    risk += min(
                        0.08,
                        (
                            heights[
                                nearby_index
                            ]
                            - heights[index]
                        )
                        / (
                            max(
                                distance,
                                5
                            ) * 20
                        )
                    )

            shading_loss = min(
                45.0,
                risk * 100
            )

            effective_annual = (
                baseline_annual
                * (
                    1
                    - shading_loss
                    / 100
                )
            )

            direct_sun_hours = (
                4380
                * (
                    1
                    - shading_loss
                    / 100
                )
            )

            shadow_method = (
                "screening_proxy"
            )

        solar_irradiation = (
            effective_annual
            * resource_ratio
        )

        usable_area = float(
            building[
                "usable_roof_area_m2"
            ]
        )

        pv_capacity = float(
            building["pv_capacity_kw"]
        )

        # Derivation and units. usable_area is square metres of roof. A
        # module of efficiency 0.20 occupies 1 / 0.20 square metres per
        # kWp, so usable_area * 0.20 is the installed kWp, the same
        # pv_capacity_kw that building_engine computes separately. One kWp
        # on a plane receiving I kWh per square metre per year produces
        # I times the derate stack product kWh per year. Therefore annual
        # generation in kWh per year is pv_capacity_kw * I * derate, where
        # derate is the product of the named terms. The 0.20 appears once,
        # inside the kWp, and must not appear again.
        annual_generation = (
            pv_capacity
            * solar_irradiation
            * derate_value
        )

        rows.append({
            "building_uid":
                building["building_uid"],

            "latitude":
                float(
                    building["latitude"]
                )
                if "latitude" in building
                else None,

            "longitude":
                float(
                    building["longitude"]
                )
                if "longitude" in building
                else None,

            "building_class":
                building["building_class"],

            "footprint_area_m2":
                float(
                    building[
                        "footprint_area_m2"
                    ]
                ),

            "height_m":
                float(
                    building["height_m"]
                ),

            "height_source":
                building[
                    "height_source"
                ],

            "usable_roof_area_m2":
                usable_area,

            "pv_capacity_kw":
                pv_capacity,

            "optimal_panel_tilt_deg":
                optimum["tilt_deg"],

            "optimal_panel_azimuth_deg":
                optimum[
                    "azimuth_deg"
                ],

            "annual_solar_irradiation_kwh_m2":
                float(
                    solar_irradiation
                ),

            "direct_sun_hours_year":
                float(
                    direct_sun_hours
                ),

            "annual_shading_loss_pct":
                float(
                    shading_loss
                ),

            "annual_pv_generation_kwh":
                float(
                    annual_generation
                ),

            "derate":
                derate_block,

            "shadow_method":
                shadow_method,

            "shading_basis":
                shadow_method
        })

    return (
        pd.DataFrame(rows),
        optimum
    )


# ---- merged from backend/app/providers/solar_resource.py ----
class SolarResourceProvider:

    def __init__(self):

        self.timeout = 20

    def get(
        self,
        latitude: float,
        longitude: float,
        data_mode: str = "real"
    ) -> dict[str, Any]:

        # BRIEF 0008. The named derate stack. Its product replaces the flat
        # ratio in every path, and it is attached to the record so the caller
        # can state the applied and NOT-modelled terms.
        stack = site_derate_stack(latitude, longitude, data_mode)
        derate_value = float(stack["value"])

        if data_mode == "offline":
            return self._offline(
                latitude,
                longitude,
                stack,
                derate_value
            )

        try:

            result = self._pvgis(
                latitude,
                longitude,
                stack,
                derate_value
            )

            if result is not None:
                return result

        except Exception:
            pass

        try:

            result = self._nasa_power(
                latitude,
                longitude,
                stack,
                derate_value
            )

            if result is not None:
                return result

        except Exception:
            pass

        return self._offline(
            latitude,
            longitude,
            stack,
            derate_value
        )

    def _pvgis(
        self,
        latitude,
        longitude,
        stack=None,
        derate_value=PERFORMANCE_RATIO
    ):

        url = (
            "https://re.jrc.ec.europa.eu/"
            "api/v5_2/PVcalc"
        )

        params = {
            "lat": latitude,
            "lon": longitude,
            "peakpower": 1,
            "loss": 14,
            "angle": max(
                10,
                min(
                    40,
                    abs(latitude) * 0.85
                )
            ),
            "aspect": 0,
            "outputformat": "json"
        }

        response = requests.get(
            url,
            params=params,
            timeout=self.timeout
        )

        response.raise_for_status()

        data = response.json()

        result = self._parse_pvgis(
            data,
            latitude,
            longitude,
            derate_value
        )

        if result is not None and stack is not None:
            result["derate"] = stack

        return result

    def _parse_pvgis(
        self,
        data: dict[str, Any],
        latitude: float | None = None,
        longitude: float | None = None,
        derate_value: float = PERFORMANCE_RATIO
    ) -> dict[str, Any] | None:
        """
        Parse a PVGIS JSON payload. Separate from the request so the shape
        can be checked without a network call.

        PVGIS returns E_d in kWh per square metre per DAY and E_y in kWh
        per kWp per YEAR, with peakpower pinned to 1. The annual plane
        insolation is therefore E_d * 365, not E_d alone. E_y already
        carries PVGIS's own losses, so it passes through as the specific
        yield and the derate stack is not applied a second time.
        """

        outputs = (
            data
            .get("outputs", {})
        )

        totals = (
            outputs
            .get("totals", {})
        )

        fixed = (
            totals
            .get("fixed", {})
        )

        annual_energy = (
            fixed
            .get("E_y")
        )

        if annual_energy is None:
            return None

        daily_irradiation = (
            fixed.get(
                "E_d"
            )
        )

        if daily_irradiation is None:
            # E_y is the annual yield per kWp, taken up to the plane in
            # kWh per square metre via the derate stack product. Invert it
            # to recover I in kWh per square metre per year. E_d is present
            # on a normal PVGIS response, so this path is rarely taken.
            annual_irradiation = (
                float(annual_energy)
                / float(derate_value)
            )
        else:
            annual_irradiation = (
                float(daily_irradiation)
                * 365.0
            )

        # Specific yield is already per kWp, so module efficiency is
        # inside it and must not be multiplied in again.
        specific_yield = float(annual_energy)

        return {
            "annual_irradiation_kwh_m2":
                annual_irradiation,

            "annual_pv_yield_kwh_per_kw":
                specific_yield,

            "specific_yield_kwh_per_kw":
                specific_yield,

            "source":
                "PVGIS",

            "confidence":
                0.90,

            "latitude":
                latitude,

            "longitude":
                longitude
        }

    def _nasa_power(
        self,
        latitude,
        longitude,
        stack=None,
        derate_value=PERFORMANCE_RATIO
    ):

        url = (
            "https://power.larc.nasa.gov/"
            "api/temporal/monthly/point"
        )

        params = {
            "parameters":
                "ALLSKY_SFC_SW_DWN",

            "community":
                "RE",

            "longitude":
                longitude,

            "latitude":
                latitude,

            "start":
                "2020",

            "end":
                "2024",

            "format":
                "JSON"
        }

        response = requests.get(
            url,
            params=params,
            timeout=self.timeout
        )

        response.raise_for_status()

        data = response.json()

        parameter = (
            data
            .get("properties", {})
            .get("parameter", {})
            .get("ALLSKY_SFC_SW_DWN", {})
        )

        values = []

        for year in parameter.values():

            if not isinstance(
                year,
                dict
            ):
                continue

            for value in year.values():

                try:
                    value = float(value)

                    if value > 0:
                        values.append(
                            value
                        )

                except Exception:
                    continue

        if not values:
            return None

        monthly_mean = (
            sum(values)
            / len(values)
        )

        annual_irradiation = (
            monthly_mean
            * 365
        )

        return {
            "annual_irradiation_kwh_m2":
                float(
                    annual_irradiation
                ),

            # Specific yield is kWh per kWp per year. The module
            # efficiency is already inside it: one kWp on the plane
            # receives annual_irradiation kWh per square metre per year
            # and the derate stack product turns that into kWh per kWp.
            # Do not multiply by 0.20 a second time.
            "annual_pv_yield_kwh_per_kw":
                float(
                    annual_irradiation
                    * derate_value
                ),

            "specific_yield_kwh_per_kw":
                float(
                    annual_irradiation
                    * derate_value
                ),

            "source":
                "NASA_POWER",

            "confidence":
                0.78,

            "derate":
                stack,

            "latitude":
                latitude,

            "longitude":
                longitude
        }

    def _offline(
        self,
        latitude,
        longitude,
        stack=None,
        derate_value=PERFORMANCE_RATIO
    ):

        latitude_factor = (
            1
            - abs(latitude - 20)
            * 0.008
        )

        latitude_factor = max(
            0.75,
            min(
                1.05,
                latitude_factor
            )
        )

        longitude_factor = (
            1
            - abs(
                longitude - 78
            )
            * 0.001
        )

        longitude_factor = max(
            0.95,
            min(
                1.02,
                longitude_factor
            )
        )

        annual_irradiation = (
            1750
            * latitude_factor
            * longitude_factor
        )

        return {
            "annual_irradiation_kwh_m2":
                float(
                    annual_irradiation
                ),

            # Specific yield is kWh per kWp per year. The module
            # efficiency is already inside it: one kWp on the plane
            # receives annual_irradiation kWh per square metre per year
            # and the derate stack product turns that into kWh per kWp.
            # Do not multiply by 0.20 a second time.
            "annual_pv_yield_kwh_per_kw":
                float(
                    annual_irradiation
                    * derate_value
                ),

            "specific_yield_kwh_per_kw":
                float(
                    annual_irradiation
                    * derate_value
                ),

            "source":
                "offline_model",

            "confidence":
                0.35,

            "derate":
                stack,

            "latitude":
                latitude,

            "longitude":
                longitude
        }
