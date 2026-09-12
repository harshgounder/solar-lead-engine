from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
import pvlib
import requests
from shapely.affinity import translate
from shapely.strtree import STRtree

# D1. The one performance ratio. Labelled ASSUMPTION: it bundles wiring,
# inverter, soiling, mismatch and temperature losses, and no source is named
# for the value. Every generation path imports this and none repeats 0.86.
PERFORMANCE_RATIO = 0.86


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
        # on a plane receiving I kWh per square metre per year, with a
        # performance ratio of 0.86, produces I * 0.86 kWh per year.
        # Therefore annual generation in kWh per year is
        # pv_capacity_kw * I * 0.86. The 0.20 appears once, inside the
        # kWp, and must not appear again.
        annual_generation = (
            pv_capacity
            * solar_irradiation
            * PERFORMANCE_RATIO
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

            "shadow_method":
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

        if data_mode == "offline":
            return self._offline(
                latitude,
                longitude
            )

        try:

            result = self._pvgis(
                latitude,
                longitude
            )

            if result is not None:
                return result

        except Exception:
            pass

        try:

            result = self._nasa_power(
                latitude,
                longitude
            )

            if result is not None:
                return result

        except Exception:
            pass

        return self._offline(
            latitude,
            longitude
        )

    def _pvgis(
        self,
        latitude,
        longitude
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

        return self._parse_pvgis(
            data,
            latitude,
            longitude
        )

    def _parse_pvgis(
        self,
        data: dict[str, Any],
        latitude: float | None = None,
        longitude: float | None = None
    ) -> dict[str, Any] | None:
        """
        Parse a PVGIS JSON payload. Separate from the request so the shape
        can be checked without a network call.

        PVGIS returns E_d in kWh per square metre per DAY and E_y in kWh
        per kWp per YEAR, with peakpower pinned to 1. The annual plane
        insolation is therefore E_d * 365, not E_d alone.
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
            # kWh per square metre via the performance ratio:
            # kWp * I * 0.86. Invert it to recover I in kWh per square
            # metre per year.
            annual_irradiation = (
                float(annual_energy)
                / PERFORMANCE_RATIO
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
        longitude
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
            # and the 0.86 performance ratio turns that into kWh per kWp.
            # Do not multiply by 0.20 a second time.
            "annual_pv_yield_kwh_per_kw":
                float(
                    annual_irradiation
                    * PERFORMANCE_RATIO
                ),

            "specific_yield_kwh_per_kw":
                float(
                    annual_irradiation
                    * PERFORMANCE_RATIO
                ),

            "source":
                "NASA_POWER",

            "confidence":
                0.78,

            "latitude":
                latitude,

            "longitude":
                longitude
        }

    def _offline(
        self,
        latitude,
        longitude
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
            # and the 0.86 performance ratio turns that into kWh per kWp.
            # Do not multiply by 0.20 a second time.
            "annual_pv_yield_kwh_per_kw":
                float(
                    annual_irradiation
                    * PERFORMANCE_RATIO
                ),

            "specific_yield_kwh_per_kw":
                float(
                    annual_irradiation
                    * PERFORMANCE_RATIO
                ),

            "source":
                "offline_model",

            "confidence":
                0.35,

            "latitude":
                latitude,

            "longitude":
                longitude
        }
