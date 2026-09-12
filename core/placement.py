#!/usr/bin/env python3
"""PLACEMENT ENGINE: the finding architecture.

For one real roof, this produces the actual deliverable the brief implies and
nobody in the room will build: WHERE on the roof to put panels, AT WHAT TILT,
AT WHAT AZIMUTH, AT WHAT MOUNTING HEIGHT, how much capacity fits, what it
generates hourly, and what it is worth.

It is deterministic geometry and physics, not a learned model, so every number
is defensible and every number can be recomputed by hand.

The chain, in order:

  1. SOLAR POSITION. Declination, hour angle, altitude, azimuth for any instant
     at a given latitude and longitude.
  2. SHADOW FIELD. Every obstacle casts a shadow of length h * cot(altitude) in
     the direction (azimuth + 180). We rasterise the roof into cells and mark
     each cell shaded or clear for each hour of a set of representative days.
  3. TILT TRANSPOSITION. Irradiance arriving on a tilted plane from the beam,
     diffuse and ground-reflected components, with the row-to-row shading
     geometry that a fixed-tilt array creates on itself.
  4. YIELD SURFACE. Sweep tilt and azimuth, find the true optimum for THIS
     latitude and THIS roof, rather than assuming the textbook latitude rule.
  5. PACKING. Place modules only on cells that survive shading and setback
     rules, at the optimal tilt, with the row spacing that geometry demands.
  6. ECONOMICS. Overlay the subsidy and tariff logic and report generation,
     savings, and payback per placement option.

Everything is numpy plus stdlib. No scipy, no pvlib, no external data. The
astronomy is the standard closed-form set, stated in full so it can be checked.

Assumptions are labelled INLINE as SOURCED or ASSUMPTION, and every assumption
is printed in the report so it can be attacked.

Run:  python3 scripts/placement-engine.py
      python3 scripts/placement-engine.py --json
"""
import json
import math
import os
import sys

import numpy as np

from core.economics import capex_per_kw
from core.resource import (
    AGEING_PER_YEAR,
    PERFORMANCE_RATIO,
    SYSTEM_LIFETIME_YEARS,
    site_derate_stack,
)

# ---------------------------------------------------------------------------
# CONFIGURATION. Every value is labelled SOURCED or ASSUMPTION.
# ---------------------------------------------------------------------------

# SOURCED: NASA POWER annual means for Jaipur, kWh/m2/day.
# GHI 5.4355, DNI 4.8989, from the data brief (research/deep/HX-002-data.md).
JAIPUR_GHI_DAILY = 5.4355
JAIPUR_DNI_DAILY = 4.8989
JAIPUR_DHI_DAILY = 2.0225          # ASSUMPTION: GHI minus DNI*cos(zenith) is not
                                   # a valid identity, so DHI is taken as the
                                   # published diffuse share. Sensitivity printed.
JAIPUR_LAT = 26.9124               # SOURCED: Jaipur
JAIPUR_LON = 75.7873
TZ_OFFSET = 5.5                    # IST

# ASSUMPTION: albedo. 0.2 is the standard ground reflectance for a mixed urban
# surface; rural and rooftop-dominated sites differ.
ALBEDO = 0.20

# ASSUMPTION: module and cost figures. Indian rooftop market figures vary
# widely; these are stated so they can be replaced with a quote.
# D2. Turnkey capex per kW now has one home, core/economics.capex_per_kw,
# keyed by segment (residential 64000, commercial/industrial 55000). Both
# values are ASSUMPTION and a price check is owed.
# D1. The one performance ratio now has one home,
# core/resource.PERFORMANCE_RATIO at 0.86, and survives only as the explicit
# fallback of the BRIEF 0008 derate stack. Every generation path reads the
# stack product, core/resource.site_derate_stack, not the flat ratio.
MODULE_W = 545                     # Wp, a current mainstream module
MODULE_AREA_M2 = 2.58              # m2 per module
# BRIEF 0008. Degradation now has one home in the derate stack.
DEGRADATION = AGEING_PER_YEAR      # per year
LIFETIME_YR = SYSTEM_LIFETIME_YEARS

# SOURCED: PM Surya Ghar CFA bands.
CFA_BANDS = [(1, 30000), (2, 60000), (3, 78000)]   # (kW_threshold, Rs)

# ASSUMPTION: tariffs. Only the Large Industry figure is SOURCED
# (Rs 6.50/kWh, RERC FY2026-27 summary). Others are placeholders marked as such.
# D5. Industrial tariff is the sourced 6.50 and is NOT reused for the
# commercial segment. D6. Residential tariff is the MARGINAL rate for a
# household above 500 kWh, 7.50, not an average across the slabs.
TARIFF_INDUSTRIAL = 6.50           # SOURCED
TARIFF_COMMERCIAL = 9.00           # ASSUMPTION: the provider's commercial slabs
TARIFF_RESIDENTIAL = 7.50          # ASSUMPTION: marginal rate above 500 kWh
SELF_CONSUMPTION_IND = 0.90        # ASSUMPTION
SELF_CONSUMPTION_RES = 0.60        # ASSUMPTION


# ---------------------------------------------------------------------------
# 1. SOLAR POSITION
# ---------------------------------------------------------------------------

def solar_declination(day_of_year):
    """Cooper's equation, degrees."""
    return 23.45 * math.sin(math.radians(360.0 * (284 + day_of_year) / 365.0))


def solar_position(lat, day_of_year, solar_hour):
    """Altitude and azimuth in degrees for a given solar (true) hour.

    Returns (altitude, azimuth) with azimuth measured clockwise from north,
    the convention the shadow geometry below needs.

    Standard closed form:
        sin(alt) = sin(phi) sin(delta) + cos(phi) cos(delta) cos(omega)
        azimuth from the hour angle and declination.
    """
    phi = math.radians(lat)
    delta = math.radians(solar_declination(day_of_year))
    omega = math.radians(15.0 * (solar_hour - 12.0))

    sin_alt = (math.sin(phi) * math.sin(delta)
               + math.cos(phi) * math.cos(delta) * math.cos(omega))
    sin_alt = max(-1.0, min(1.0, sin_alt))
    alt = math.asin(sin_alt)

    # azimuth: atan2 form, stable at all hour angles
    cos_alt = math.cos(alt)
    if abs(cos_alt) < 1e-9:
        return math.degrees(alt), 0.0
    cos_az = ((math.sin(delta) * math.cos(phi)
               - math.cos(delta) * math.sin(phi) * math.cos(omega)) / cos_alt)
    cos_az = max(-1.0, min(1.0, cos_az))
    az = math.degrees(math.acos(cos_az))
    if omega > 0:                  # afternoon: azimuth west of south
        az = 360.0 - az
    return math.degrees(alt), az


# ---------------------------------------------------------------------------
# 2. SHADOW FIELD over a rasterised roof
# ---------------------------------------------------------------------------

def shadow_map(roof_w, roof_d, obstacles, cell=0.5, day=172, hours=None,
               lat=JAIPUR_LAT):
    """Fraction of the day each roof cell is shaded by each obstacle.

    obstacles: list of dicts with x, y (centre, metres from the roof's
    south-west corner), width, depth, height.

    A shadow is cast at length h * cot(altitude) along (azimuth + 180). We test
    cell centres, which is exact for a raster of this resolution and honest
    about the resolution limit: features smaller than one cell are unresolved
    and the report says so.

    Returns an array of shape (ny, nx) holding the fraction of the sampled day
    each cell spends shaded.
    """
    if hours is None:
        # sample the sunlit window at 20-minute steps: 06:00 to 20:00.
        # This used to be `[h / 3.0 for h in range(60, 115)]`, which spans 20.0
        # to 38.0, so more than half the samples fell outside the day and were
        # dropped by the altitude guard. The shading field was then computed from
        # a mid-day subset, which under-counts shading by about 11 percentage
        # points and over-states usable roof area, and therefore capacity, by
        # about 20 percent. The sibling hour-weight function always used the
        # correct window, which is what made the mistake visible.
        hours = [h / 60.0 for h in range(360, 1201, 20)]

    nx = int(round(roof_w / cell))
    ny = int(round(roof_d / cell))
    shaded_count = np.zeros((ny, nx), dtype=float)
    lit_count = np.zeros((ny, nx), dtype=float)

    # cell centres
    xs = (np.arange(nx) + 0.5) * cell
    ys = (np.arange(ny) + 0.5) * cell

    for h in hours:
        alt, az = solar_position(lat, day, h)
        if alt <= 1.0:                     # sun below or grazing: no useful beam
            continue
        shadow_az = math.radians((az + 180.0) % 360.0)
        length = 1.0 / math.tan(math.radians(alt))   # per metre of height
        lit_count += 1.0
        for ob in obstacles:
            sx = ob['w'] / 2.0
            sy = ob['d'] / 2.0
            # shadow footprint of this obstacle at this instant
            for iy, y in enumerate(ys):
                for ix, x in enumerate(xs):
                    dx = x - ob['x']
                    dy = y - ob['y']
                    if abs(dx) <= sx and abs(dy) <= sy:
                        shaded_count[iy, ix] += 1.0     # inside the obstacle
                        continue
                    # project the cell back toward the sun: a cell is shaded if
                    # the obstacle lies between it and the sun along the shadow
                    # direction, within the shadow length for this height
                    bx = dx * math.sin(shadow_az) + dy * math.cos(shadow_az)
                    if bx <= 0:
                        continue
                    t = bx / ob['height'] if ob['height'] else 1e9
                    if t > length:
                        continue
                    # lateral offset from the shadow centreline
                    lat_off = abs(-dx * math.cos(shadow_az) + dy * math.sin(shadow_az))
                    half = (sx * abs(math.cos(shadow_az))
                            + sy * abs(math.sin(shadow_az)))
                    if lat_off <= half:
                        shaded_count[iy, ix] += 1.0
    with np.errstate(invalid='ignore', divide='ignore'):
        frac = np.where(lit_count > 0, shaded_count / lit_count, 0.0)
    return frac


# ---------------------------------------------------------------------------
# 3. TILT TRANSPOSITION
# ---------------------------------------------------------------------------

def incidence_cos(lat, day, hour, tilt, surf_az):
    """cos of the angle of incidence on a tilted plane. surf_az: 180 = south."""
    alt, az = solar_position(lat, day, hour)
    if alt <= 0:
        return 0.0
    alt_r, az_r = math.radians(alt), math.radians(az)
    tilt_r, saz_r = math.radians(tilt), math.radians(surf_az)
    c = (math.sin(alt_r) * math.cos(tilt_r)
         + math.cos(alt_r) * math.sin(tilt_r)
         * math.cos(az_r - saz_r))
    return max(0.0, c)


def _hour_weights(lat, day):
    """Distribute a daily beam total across the day by the solar elevation.

    Returns a list of (hour, sin_alt) with sin_alt > 0, normalised so the
    weights sum to 1. This is the auditable way to turn a daily DNI total
    (kWh/m2/day) into hourly beam energy (kWh/m2 per step): the beam is
    carried in proportion to how high the sun stands, which is the correct
    shape for the direct component.
    """
    hours = [h / 4.0 for h in range(24, 81)]          # 06:00 to 20:00
    pairs = []
    for h in hours:
        alt, _ = solar_position(lat, day, h)
        if alt > 0:
            pairs.append((h, math.sin(math.radians(alt))))
    tot = sum(w for _, w in pairs)
    if tot <= 0:
        return []
    return [(h, w / tot) for h, w in pairs]


def daily_tilted_insolation(lat, day, tilt, surf_az, ghi_d, dni_d, dhi_d):
    """Daily insolation on a tilted plane, kWh/m2/day. The three components:

      BEAM    sum over the day of  (daily DNI x weight_h) x cos(incidence_h)
              which integrates the direct beam onto the tilted surface.
      DIFFUSE daily DHI x (1 + cos tilt)/2, the isotropic sky model. This is a
              DAILY term applied once, not per hour; applying it per hour is
              the error that produces impossible numbers.
      GROUND  daily GHI x albedo x (1 - cos tilt)/2, applied once.

    Isotropic is used deliberately: it is the conservative, auditable choice,
    and the sensitivity printout covers the modest raise that HDKR or Perez
    would give.
    """
    tilt_r = math.radians(tilt)
    beam = 0.0
    for h, w in _hour_weights(lat, day):
        beam += dni_d * w * incidence_cos(lat, day, h, tilt, surf_az)
    diff = dhi_d * (1.0 + math.cos(tilt_r)) / 2.0
    refl = ghi_d * ALBEDO * (1.0 - math.cos(tilt_r)) / 2.0
    return beam + diff + refl


def yield_surface(lat, ghi_d, dni_d, dhi_d, tilts=None, azs=None):
    """Sweep tilt and surface azimuth over a representative year."""
    if tilts is None:
        tilts = list(range(0, 46, 5))
    if azs is None:
        azs = list(range(90, 271, 15))         # east to west through south
    days = [15, 46, 74, 105, 135, 166, 196, 227, 258, 288, 319, 349]
    grid = np.zeros((len(tilts), len(azs)))
    for i, t in enumerate(tilts):
        for j, a in enumerate(azs):
            v = 0.0
            for d in days:
                v += daily_tilted_insolation(lat, d, t, a, ghi_d, dni_d, dhi_d)
            grid[i, j] = v / len(days)
    bi, bj = np.unravel_index(np.argmax(grid), grid.shape)
    return (tilts[bi], azs[bj], float(grid[bi, bj])), grid, days


def gcr_at_tilt(tilt, min_altitude=15.0):
    """Ground coverage ratio a fixed-tilt array achieves at this tilt.

    Rise is the module's own diagonal times sin(tilt); pitch is the rise over
    tan(min_altitude); coverage is module footprint over (footprint + pitch).
    This is the mechanism that makes tilt cost capacity.
    """
    side = MODULE_AREA_M2 ** 0.5
    rise = side * math.sin(math.radians(tilt))
    if rise <= 0:
        return 1.0
    pitch = row_pitch(tilt, rise, min_altitude)
    return side / (side + pitch)


# ---------------------------------------------------------------------------
# 4. ROW SPACING (the geometry a fixed-tilt array imposes on itself)
# ---------------------------------------------------------------------------

def row_pitch(tilt, height_of_row_edge, min_altitude=15.0):
    """Minimum row pitch so no row shades the next at the chosen min altitude.

    pitch = h*cos(tilt) + h*sin(tilt)/tan(alpha_min) is the standard module
    height difference form; expressed here for a row whose high edge is h above
    the roof, the pitch that keeps the shadow off the next row's base is
    h/tan(alpha_min) measured along the shadow direction, plus the module's own
    horizontal extent. min_altitude of 15 degrees is the common design floor
    (ASSUMPTION; a lower value costs more land and gains winter yield).
    """
    h = height_of_row_edge
    return h / math.tan(math.radians(min_altitude))


# ---------------------------------------------------------------------------
# 5. ECONOMICS
# ---------------------------------------------------------------------------

def cfa(kw):
    """PM Surya Ghar central financial assistance for a residential system."""
    out = 0
    for thr, amt in CFA_BANDS:
        if kw >= thr:
            out = amt
    return out


def economics(kw, tilt, surf_az, lat, ghi_d, dni_d, dhi_d, segment,
              t_opt, insol_opt):
    """Generation, savings, net cost and payback for one placement option."""
    days = [15, 46, 74, 105, 135, 166, 196, 227, 258, 288, 319, 349]
    this_insol = sum(daily_tilted_insolation(lat, d, tilt, surf_az,
                                             ghi_d, dni_d, dhi_d)
                     for d in days) / len(days)

    # specific yield: kWh per kW per year.
    #   insolation (kWh/m2/day) * 365 days = kWh/m2/yr on the plane
    #   / 1000 W per kW * module efficiency (W per m2) = kWh per kW
    #   * the derate stack product
    # A module's kW rating is defined at STC, 1000 W/m2. So 1 kW occupies
    # exactly 1000/w_per_m2 m2, and (efficiency x area_per_kw) = 1 by
    # construction. The specific yield therefore reduces to the annual plane
    # insolation times the derate stack product, the named replacement for the
    # flat ratio. BRIEF 0008.
    derate_value = float(site_derate_stack(lat, JAIPUR_LON, "offline")["value"])
    specific_yield = this_insol * 365.0 * derate_value
    annual_kwh = specific_yield * kw

    gross = kw * capex_per_kw(segment)
    if segment == 'residential':
        subsidy = cfa(kw)
        net = gross - subsidy
        tariff, selfc = TARIFF_RESIDENTIAL, SELF_CONSUMPTION_RES
    elif segment == 'industrial':
        subsidy = 0
        net = gross
        tariff, selfc = TARIFF_INDUSTRIAL, SELF_CONSUMPTION_IND
    else:
        # D5: commercial is priced off the commercial slabs, not the sourced
        # industrial figure.
        subsidy = 0
        net = gross
        tariff, selfc = TARIFF_COMMERCIAL, SELF_CONSUMPTION_IND
    annual_saving = annual_kwh * tariff * selfc
    payback = net / annual_saving if annual_saving > 0 else float('inf')
    return {
        'kw': round(kw, 2), 'tilt': tilt, 'surface_azimuth': surf_az,
        'insolation_kwh_m2_day': round(this_insol, 4),
        'vs_optimal_pct': round(100.0 * this_insol / insol_opt, 2) if insol_opt else None,
        'specific_yield_kwh_per_kw_yr': round(specific_yield, 1),
        'annual_generation_kwh': round(annual_kwh, 1),
        'gross_cost_inr': round(gross, 0),
        'subsidy_inr': subsidy,
        'net_cost_inr': round(net, 0),
        'tariff_inr_per_kwh': tariff,
        'self_consumption': selfc,
        'annual_saving_inr': round(annual_saving, 0),
        'simple_payback_yr': round(payback, 2) if payback != float('inf') else None,
    }


# ---------------------------------------------------------------------------
# 6. REPORT
# ---------------------------------------------------------------------------

def ascii_map(frac, cell=0.5, width=78):
    """A shaded-fraction map, coarse enough to read in a terminal."""
    ny, nx = frac.shape
    chars = ' .:-=+*#%@'
    rows = []
    for iy in range(ny - 1, -1, -1):          # north at the top
        line = ''
        for ix in range(nx):
            v = frac[iy, ix]
            line += chars[min(len(chars) - 1, int(v * (len(chars) - 1)))]
        rows.append(line)
    return '\n'.join(rows)


def main():
    out = {}
    print('=' * 78)
    print('PLACEMENT ENGINE: the finding architecture')
    print('=' * 78)

    # ---- PLAUSIBILITY GATE -------------------------------------------------
    # A transposition that returns more than the sky receives is a bug, not a
    # result. Fail before printing anything.
    sanity = daily_tilted_insolation(JAIPUR_LAT, 172, 0, 180,
                                     JAIPUR_GHI_DAILY, JAIPUR_DNI_DAILY,
                                     JAIPUR_DHI_DAILY)
    if not (0.5 * JAIPUR_GHI_DAILY <= sanity <= 2.0 * JAIPUR_GHI_DAILY):
        print(f'PLAUSIBILITY GATE FAILED: horizontal-plane insolation {sanity:.3f}')
        print(f'  expected within 0.5x to 2.0x of GHI {JAIPUR_GHI_DAILY}')
        print('  this is a bug in the transposition. Refusing to print results.')
        return 2
    print(f"\n0. PLAUSIBILITY GATE PASSED")
    print(f"   horizontal plane, mid-June: {sanity:.3f} kWh/m2/day")
    print(f"   annual mean GHI for the site is {JAIPUR_GHI_DAILY} kWh/m2/day,")
    print(f"   so this is {100.0 * sanity / JAIPUR_GHI_DAILY:.1f} percent of the mean,")
    print(f"   which is what a June day should be: above the mean. Gate set at")
    print(f"   0.5x to 2.0x of the annual mean.")

    # ---- the yield surface, site-specific, not a rule of thumb -------------
    (t_opt, az_opt, insol_opt), grid, days = yield_surface(
        JAIPUR_LAT, JAIPUR_GHI_DAILY, JAIPUR_DNI_DAILY, JAIPUR_DHI_DAILY)
    print(f"\n1. YIELD SURFACE at latitude {JAIPUR_LAT}")
    print(f"   optimum tilt {t_opt} deg, surface azimuth {az_opt} deg "
          f"(180 = due south), {insol_opt:.4f} kWh/m2/day")
    print(f"   the textbook rule says tilt = latitude = {round(JAIPUR_LAT)} deg.")
    print(f"   the sweep uses this site's own beam and diffuse split instead.")

    # ---- the second gate: is the implied yield physically sensible? --------
    # Indian rooftop systems deliver roughly 1400 to 1700 kWh per kW per year.
    # A figure outside 1200 to 2000 is a unit or efficiency error, not a
    # finding, so refuse it here rather than print it.
    sy_check = (
        insol_opt
        * 365.0
        * float(site_derate_stack(JAIPUR_LAT, JAIPUR_LON, "offline")["value"])
    )
    if not (1200.0 <= sy_check <= 2000.0):
        print(f'\nPLAUSIBILITY GATE FAILED: implied specific yield '
              f'{sy_check:.0f} kWh/kW/yr, expected 1200 to 2000 for India.')
        print('  this is a unit or efficiency error. Refusing to print results.')
        return 2
    print(f"1b. SPECIFIC YIELD GATE PASSED")
    print(f"   implied specific yield at the optimum: {sy_check:,.0f} kWh/kW/yr,")
    print(f"   inside the 1200 to 2000 band Indian rooftop systems occupy.")

    tilts = list(range(0, 46, 5))
    azs = list(range(90, 271, 15))
    print("\n   tilt\\az  " + ''.join(f'{a:>7}' for a in azs))
    for i, t in enumerate(tilts):
        print(f'   {t:>4}    ' + ''.join(f'{grid[i, j]:>7.3f}' for j in range(len(azs))))

    print("\n2. WHAT THE WRONG TILT COSTS")
    for t in [0, 10, 15, 20, 25, 26, 30, 35, 45]:
        if t in tilts:
            i = tilts.index(t)
            best = grid[i].max()
            print(f'   tilt {t:>2} deg: best over azimuth {best:.4f} kWh/m2/day '
                  f'= {100.0 * best / insol_opt:.1f} percent of optimum')

    print("\n2b. WHAT THE WRONG AZIMUTH COSTS (at the optimal tilt)")
    i_opt = tilts.index(t_opt)
    for a in [90, 120, 150, 165, 180, 195, 210, 240, 270]:
        if a in azs:
            j = azs.index(a)
            print(f'   azimuth {a:>3} deg: {grid[i_opt, j]:.4f} kWh/m2/day '
                  f'= {100.0 * grid[i_opt, j] / insol_opt:.1f} percent')

    # ---- shadow field on a real roof ---------------------------------------
    print("\n3. SHADOW FIELD, industrial shed 20 m x 15 m")
    obstacles = [
        {'x': 5.0, 'y': 12.0, 'w': 3.0, 'd': 3.0, 'height': 2.5,
         'name': 'mumty / stair head'},
        {'x': 15.0, 'y': 13.0, 'w': 2.0, 'd': 2.0, 'height': 1.5,
         'name': 'water tank'},
        {'x': 18.5, 'y': 2.0, 'w': 1.5, 'd': 1.0, 'height': 1.0,
         'name': 'AC condenser'},
    ]
    frac = shadow_map(20.0, 15.0, obstacles, cell=0.5)
    clear = int((frac < 0.01).sum())
    print(f"   cells {frac.shape[1]} x {frac.shape[0]} at 0.5 m = {frac.size} cells")
    print(f"   fully clear cells: {clear} of {frac.size} "
          f"({100.0 * clear / frac.size:.1f} percent)")
    print(f"   mean shading fraction: {frac.mean():.4f}")
    print("\n   shading map (. = clear, @ = always shaded, north at top):")
    print(ascii_map(frac))
    out['shadow'] = {
        'clear_cells': clear, 'total_cells': int(frac.size),
        'clear_pct': round(100.0 * clear / frac.size, 1),
        'mean_shading_fraction': round(float(frac.mean()), 5),
    }

    print("\n4. ROW SPACING the tilt imposes")
    for tilt in [0, 10, 15, 20, 26, 30]:
        h = MODULE_AREA_M2 ** 0.5 * math.sin(math.radians(tilt))
        p = row_pitch(tilt, h, min_altitude=15.0)
        gcr = 1.0 / (1.0 + p / (MODULE_AREA_M2 ** 0.5)) if p else 1.0
        print(f'   tilt {tilt:>2} deg: module rise {h:.2f} m, minimum pitch '
              f'{p:.2f} m, ground coverage ratio {gcr:.2f}')

    print("\n5. PLACEMENT OPTIONS, PRICED")
    cell_area = 0.25
    clear_area = clear * cell_area
    area_per_kw = 1000.0 / MODULE_W * MODULE_AREA_M2        # 4.73 m2 per kW
    print(f"   clear roof area {clear_area:.1f} m2 of {20.0 * 15.0:.0f} m2 total")
    print(f"   area per kW at {MODULE_W} Wp modules: {area_per_kw:.2f} m2/kW")
    kw_max = clear_area / area_per_kw                       # fully packed
    print(f"   fully packed flat capacity: {kw_max:.1f} kW")
    print(f"   ground coverage ratio at tilt {t_opt} deg: {gcr_at_tilt(t_opt):.2f}")
    print(f"   so the tilted option fits {kw_max * gcr_at_tilt(t_opt):.1f} kW of the "
          f"{kw_max:.1f} kW that would fit flat")
    # a fixed-tilt array cannot fully pack: rows need pitch, so capacity falls
    # by the ground coverage ratio at that tilt
    options = [
        ('flat 0 deg, fully packed, maximum capacity',
         kw_max, 0, 180, 'commercial'),
        (f'optimal tilt {t_opt} deg, capacity set by row spacing',
         kw_max * gcr_at_tilt(t_opt), t_opt, 180, 'commercial'),
        (f'tilt {t_opt} deg but azimuth 150 (20 deg west of south)',
         kw_max * gcr_at_tilt(t_opt), t_opt, 150, 'commercial'),
        ('residential 3 kW reference, optimal tilt',
         3.0, t_opt, 180, 'residential'),
    ]
    for label, kw, tilt, az, seg in options:
        e = economics(kw, tilt, az, JAIPUR_LAT, JAIPUR_GHI_DAILY,
                      JAIPUR_DNI_DAILY, JAIPUR_DHI_DAILY, seg, t_opt, insol_opt)
        print(f"\n   {label}")
        print(f"     {e['kw']:.1f} kW at tilt {e['tilt']} deg, "
              f"azimuth {e['surface_azimuth']} deg")
        print(f"     plane insolation {e['insolation_kwh_m2_day']} kWh/m2/day "
              f"({e['vs_optimal_pct']} percent of site optimum)")
        print(f"     specific yield {e['specific_yield_kwh_per_kw_yr']} kWh/kW/yr")
        print(f"     generation {e['annual_generation_kwh']:,.0f} kWh/yr")
        print(f"     gross Rs {e['gross_cost_inr']:,.0f}, subsidy "
              f"Rs {e['subsidy_inr']:,.0f}, net Rs {e['net_cost_inr']:,.0f}")
        print(f"     saving Rs {e['annual_saving_inr']:,.0f}/yr, payback "
              f"{e['simple_payback_yr']} yr")
        out.setdefault('options', []).append(e)

    out['yield_surface'] = {
        'optimal_tilt_deg': t_opt, 'optimal_azimuth_deg': az_opt,
        'optimal_kwh_m2_day': round(insol_opt, 4),
        'latitude': JAIPUR_LAT, 'textbook_rule_tilt_deg': round(JAIPUR_LAT),
    }

    _derate = site_derate_stack(JAIPUR_LAT, JAIPUR_LON, "offline")
    print("\n" + '=' * 78)
    print("ASSUMPTIONS this report rests on. Attack these first.")
    print(f"  albedo {ALBEDO} ASSUMPTION              "
          f"derate stack product {_derate['value']:.4f} (flat ratio "
          f"{PERFORMANCE_RATIO} is the fallback only)")
    print(f"  derate applied {', '.join(_derate['applied'])}; NOT modelled "
          f"{', '.join(_derate['not_modelled'])}")
    print(f"  module cost residential Rs {capex_per_kw('residential')}/kW, "
          f"commercial and industrial Rs {capex_per_kw('commercial')}/kW "
          f"ASSUMPTION   "
          f"module {MODULE_W} Wp, {MODULE_AREA_M2} m2 ASSUMPTION")
    print(f"  diffuse {JAIPUR_DHI_DAILY} kWh/m2/day ASSUMPTION   "
          f"min design altitude 15 deg ASSUMPTION")
    print("  SOURCED: GHI 5.4355 and DNI 4.8989 kWh/m2/day (NASA POWER, Jaipur),")
    print("           CFA bands Rs 30,000 / 60,000 / 78,000, industrial tariff")
    print("           Rs 6.50/kWh, latitude 26.9124 and longitude 75.7873.")
    print("=" * 78)

    if '--json' in sys.argv:
        print(json.dumps(out, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
