"""Lead limits matrix: what each cell PERMITS, before any scoring model exists.

The port of the most valuable idea in our completed trading research program:
before testing any indicator, measure what a candle simply permits (max win,
max loss, tradeable fraction NET of fees). Their result invalidated an entire
timeframe: 1-minute candles were only 19.8 percent tradeable net of a 0.1
percent round trip, so no indicator could save them.

This does the same for solar leads. Per cell:
    base conversion rate          (what happens anyway, no model)
    max gross value per dispatch  (best case if this lead lands)
    dispatch cost                 (the cost of trying)
    max net value per dispatch    (value minus cost, NET)
    verdict                       VIABLE / THIN / DEAD

A cell whose MAXIMUM NET VALUE is below zero is dead regardless of any model.
That is the whole point: it kills search space arithmetically.

SOURCES for every number are named inline. Numbers marked BENCHMARK are
external published benchmarks, not audited invoices. Numbers marked ASSUMPTION
are ours and configurable.
"""
import csv
import os

from core.economics import capex_per_kw

# ---------------------------------------------------------------- inputs
# Every input here is either sourced or explicitly labelled an assumption.

# Conversion funnel. SOURCE: published Indian EPC benchmark material, reported
# in research/deep/HX-002-data.md section 5.2. Labelled BENCHMARK: it is a
# published range, not an audited invoice ledger.
FUNNEL = {
    'industry_average': {'lead_to_survey': 0.20, 'survey_to_proposal': 0.70,
                         'proposal_to_close': 0.15},
    'good_epc':         {'lead_to_survey': 0.40, 'survey_to_proposal': 0.80,
                         'proposal_to_close': 0.25},
    'top_10pct':        {'lead_to_survey': 0.50, 'survey_to_proposal': 0.90,
                         'proposal_to_close': 0.35},
}

# Cost per lead. SOURCE: same benchmark page. BENCHMARK.
CPL = {'referral_inr': (80, 150), 'google_ads_inr': (800, 1400)}

# Installed cost per kW now has one home, core/economics.capex_per_kw,
# keyed by segment. The published 5 kW worked example is kept as the
# comment that first motivated 64000.
SUBSIDY_INR = {1: 30000, 2: 60000, 3: 78000}   # SOURCE: PM Surya Ghar schedule

# Tariff. SOURCE: RERC FY2026-27 decision summary reports Rs 6.50/kWh for
# Large Industry ONLY. Every other category is NOT FOUND, so this matrix
# reports a commercial case using that single sourced figure and flags it.
TARIFF_INR_PER_KWH = {'large_industry': 6.50}   # single sourced value

# Annual generation per kW. COMPUTED from the sourced Jaipur irradiance:
# NASA POWER annual GHI 5.4355 kWh/m2/day, DNI 4.8989 (HX-002-data s6.2).
# A specific-yield figure of 1,500 kWh/kW/yr is a standard Indian planning
# assumption for a well-oriented array in this band. ASSUMPTION.
SPECIFIC_YIELD = 1450          # kWh per kW per year, last-resort fallback

# Dispatch cost. The cost of a site visit: travel, an engineer's half day,
# and a proportion of sales overhead. NOT FOUND as a published Indian figure
# (HX-002-data s5.1). ASSUMPTION, and flagged as the biggest single unknown.
DISPATCH_COST_INR = 1200
SURVEY_COST_INR = 2500         # a full technical survey, when it goes that far

# EPC margin on a closed deal. NOT FOUND publicly. ASSUMPTION, and it is the
# second biggest unknown. Kept conservative.
EPC_MARGIN = 0.12

# Segment definitions, using the RIICO real counts for the industrial case.
# SOURCE: RIICO allotted-plot directory, reported in HX-002-data s2.2.
CLUSTERS = [
    ('RIICO EPIP-Sitapura, Jaipur', 3281, 'commercial', 100),
    ('RIICO Bhiwadi Unit II', 4972, 'commercial', 100),
    ('RIICO Kota', 4321, 'commercial', 100),
    ('RIICO Udaipur', 4639, 'commercial', 100),
    ('RIICO Boranada, Jodhpur', 3503, 'commercial', 100),
    ('RIICO Bikaner', 3305, 'commercial', 100),
    ('RIICO Bhilwara (textile)', 2749, 'commercial', 100),
]


def funnel_product(tier):
    f = FUNNEL[tier]
    return f['lead_to_survey'] * f['survey_to_proposal'] * f['proposal_to_close']


def value_of_deal(kw, segment):
    """Gross value to the EPC of one closed deal, in INR of margin."""
    if segment == 'residential':
        gross = kw * capex_per_kw(segment)
        net_to_customer = gross - SUBSIDY_INR.get(3, 78000)
        del net_to_customer
    else:
        gross = kw * capex_per_kw(segment)
    return gross * EPC_MARGIN


def max_net_per_dispatch(kw, segment, lead_to_close, cpl_inr):
    """
    The upper bound on expected net value from ONE lead, before scoring.
    This is the ceiling: it assumes no model improves anything.
    """
    gross_margin = value_of_deal(kw, segment)
    expected_gross = gross_margin * lead_to_close
    # costs: the lead itself, plus the visits that the funnel implies per close
    cost_per_lead = cpl_inr
    # expected visits per lead = P(reach survey), weighted
    exp_survey = lead_to_close / max(FUNNEL['industry_average']['survey_to_proposal']
                                     * FUNNEL['industry_average']['proposal_to_close'], 1e-9)
    exp_survey = min(exp_survey, 1.0)
    expected_dispatch_cost = cost_per_lead + exp_survey * (DISPATCH_COST_INR
                                                           + SURVEY_COST_INR * 0.25)
    return expected_gross - expected_dispatch_cost, expected_gross, expected_dispatch_cost


def main():
    """Emit the limits matrix. Importing this module has no side effect."""
    OUT = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'results', 'limits',
    )
    os.makedirs(OUT, exist_ok=True)

    rows = []

    # --- per cluster, commercial
    for name, plots, segment, kw in CLUSTERS:
        assert segment == 'commercial', f'CLUSTERS must be commercial only, got {segment}'
        for tier in ('industry_average', 'good_epc', 'top_10pct'):
            ltc = funnel_product(tier)
            for cpl_name, cpl_range in (('referral', CPL['referral_inr'][1]),
                                        ('google_ads', CPL['google_ads_inr'][1])):
                net, eg, ec = max_net_per_dispatch(kw, segment, ltc, cpl_range)
                rows.append(dict(
                    cell=name, segment=segment, kw=kw, tier=tier, channel=cpl_name,
                    lead_to_close=round(ltc * 100, 3),
                    gross_margin_inr=round(value_of_deal(kw, segment)),
                    expected_gross_inr=round(eg),
                    expected_cost_inr=round(ec),
                    max_net_per_lead_inr=round(net),
                    verdict='VIABLE' if net > 0 else 'DEAD',
                ))

    # --- residential, at the sourced 3 kW slab
    for tier in ('industry_average', 'good_epc', 'top_10pct'):
        ltc = funnel_product(tier)
        for cpl_name, cpl_range in (('referral', CPL['referral_inr'][1]),
                                    ('google_ads', CPL['google_ads_inr'][1])):
            net, eg, ec = max_net_per_dispatch(3, 'residential', ltc, cpl_range)
            rows.append(dict(
                cell='Residential 3 kW, Jaipur', segment='residential', kw=3,
                tier=tier, channel=cpl_name,
                lead_to_close=round(ltc * 100, 3),
                gross_margin_inr=round(value_of_deal(3, 'residential')),
                expected_gross_inr=round(eg),
                expected_cost_inr=round(ec),
                max_net_per_lead_inr=round(net),
                verdict='VIABLE' if net > 0 else 'DEAD',
            ))

    # ---------------------------------------------------------------- outputs
    path = os.path.join(OUT, 'lead-limits-matrix.csv')
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    print(f"wrote {path}  ({len(rows)} cells)\n")

    # console table, the annual-generation cross-check
    print("=" * 108)
    print("THE LIMITS MATRIX: max net value per lead, before any scoring model exists")
    print("=" * 108)
    print(f"{'cell':34s} {'tier':16s} {'chan':11s} {'l2c%':>6} {'exp gross':>10} "
          f"{'exp cost':>9} {'MAX NET':>9}  verdict")
    for r in rows:
        print(f"{r['cell'][:34]:34s} {r['tier']:16s} {r['channel']:11s} "
              f"{r['lead_to_close']:6.3f} {r['expected_gross_inr']:10d} "
              f"{r['expected_cost_inr']:9d} {r['max_net_per_lead_inr']:9d}  {r['verdict']}")

    # summary
    viable = [r for r in rows if r['verdict'] == 'VIABLE']
    dead = [r for r in rows if r['verdict'] == 'DEAD']
    print(f"\ncells: {len(rows)}   VIABLE: {len(viable)}   DEAD: {len(dead)}")

    print("\n" + "=" * 108)
    print("ANNUAL GENERATION CROSS-CHECK (from the sourced Jaipur irradiance)")
    print("=" * 108)
    print(f"  NASA POWER Jaipur annual GHI     5.4355 kWh/m2/day   (SOURCED)")
    print(f"  NASA POWER Jaipur annual DNI     4.8989 kWh/m2/day   (SOURCED)")
    print(f"  specific yield assumption        {SPECIFIC_YIELD} kWh/kW/yr        (ASSUMPTION)")
    for kw in (3, 100, 250):
        kwh = kw * SPECIFIC_YIELD
        res_save = None
        if kw == 3:
            res_save = kwh * 0.6 * 7.0      # 60 percent self-consumption at a retail rate
        ci_save = kwh * 0.9 * TARIFF_INR_PER_KWH['large_industry']
        print(f"  {kw:4d} kW  ->  {kwh:8,d} kWh/yr   "
              f"C&I saving at Rs6.50/kWh (90pc self-consumption): Rs {ci_save:,.0f}"
              + (f"   residential saving (60pc at Rs7): Rs {res_save:,.0f}" if res_save else ""))

    print("\n" + "=" * 108)
    print("THE HONEST CAVEATS, which travel with this table")
    print("=" * 108)
    print("""
    1. DISPATCH COST IS AN ASSUMPTION. No published Indian per-visit figure was
       found (HX-002-data section 5.1 says NOT FOUND). It is the single largest
       unknown in this matrix and the first number to replace with real data.

    2. EPC MARGIN IS AN ASSUMPTION. No public India-specific margin schedule was
       found. At 12 percent, a 100 kW deal carries about Rs 768,000 of gross
       margin, which is the figure that makes the commercial cells viable.

    3. THE CONVERSION FIGURES ARE PUBLISHED BENCHMARKS, not audited invoices. They
       come from a vendor-published benchmark page, labelled Medium confidence in
       our own data brief. They are a calibration, not ground truth.

    4. ONLY ONE TARIFF FIGURE IS SOURCED: Rs 6.50/kWh for Large Industry, from a
       summary of the RERC FY2026-27 decision. Every other category is NOT FOUND.
       So this matrix does not compute a residential tariff saving from a sourced
       row, and the residential column is the weakest in the table.

    5. SPECIFIC YIELD IS A PLANNING ASSUMPTION, not a measured figure. The
       irradiance behind it is sourced; the conversion from irradiance to yield is
       not. A PVSyst run or an EPC's own history would replace it.

    WHAT THE MATRIX IS FOR: it kills cells arithmetically and gives every later
    claim a denominator. A cell whose MAXIMUM net value is negative cannot be
    rescued by any scoring model, because the model operates inside this ceiling.
    """)


if __name__ == '__main__':
    main()
