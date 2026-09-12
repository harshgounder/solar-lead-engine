from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

# BRIEF 0008. Ageing now has one home, the derate stack in core/resource.py.
# Both callers import it so the 0.005 cannot drift between generation and the
# cash flow.
from core.resource import AGEING_PER_YEAR

# D2. The one home for turnkey capex per kW. Both values are ASSUMPTION:
# neither is sourced and a price check is owed. Residential carries the old
# planning figure of 64000; commercial and industrial carry 55000.
CAPEX_PER_KW_INR = {
    "residential": 64000.0,
    "commercial": 55000.0,
    "industrial": 55000.0,
    "institutional": 55000.0,
}


def capex_per_kw(segment: str) -> float:
    """Turnkey capex in INR per kW for a segment. Units: INR per kW."""
    return CAPEX_PER_KW_INR.get((segment or "").lower(), 55000.0)


# ---- merged from backend/app/engines/economics_engine.py ----
def calculate_emi(
    principal_rs: float,
    annual_interest_rate: float,
    years: int
):

    if principal_rs <= 0:
        return 0.0

    months = years * 12

    monthly_rate = (
        annual_interest_rate
        / 12
    )

    if monthly_rate == 0:
        return (
            principal_rs
            / months
        )

    factor = (
        (1 + monthly_rate)
        ** months
    )

    return (
        principal_rs
        * monthly_rate
        * factor
        / (factor - 1)
    )


def calculate_irr(
    cashflows: list[float]
):

    if len(cashflows) < 2:
        return 0.0

    low = -0.99
    high = 2.0

    def npv(rate):

        return sum(
            value
            / (
                (1 + rate) ** period
            )
            for period, value
            in enumerate(
                cashflows
            )
        )

    low_npv = npv(low)
    high_npv = npv(high)

    if (
        low_npv * high_npv > 0
    ):
        return 0.0

    for _ in range(150):

        mid = (
            low + high
        ) / 2

        value = npv(mid)

        if abs(value) < 1e-7:
            return mid * 100

        if value > 0:
            low = mid
        else:
            high = mid

    return (
        (low + high) / 2
    ) * 100


def calculate_project_economics(
    capacity_kw: float,
    annual_generation_kwh: float,
    annual_consumption_kwh: float,
    tariff_rs_kwh: float,
    segment: str,
    capex_per_kw_inr: float | None = None,
    subsidy_rs: float = 0,
    annual_degradation: float = AGEING_PER_YEAR,
    annual_opex_fraction: float = 0.01,
    lifetime_years: int = 25
):
    # D2. None means read the one segment-keyed home. An explicit number still
    # overrides it for a sensitivity run.
    if capex_per_kw_inr is None:
        capex_per_kw_inr = capex_per_kw(segment)

    gross_capex = (
        capacity_kw
        * capex_per_kw_inr
    )

    net_capex = max(
        0,
        gross_capex
        - subsidy_rs
    )

    cashflows = [
        -net_capex
    ]

    annual_savings = []

    for year in range(
        1,
        lifetime_years + 1
    ):

        generation = (
            annual_generation_kwh
            * (
                1
                - annual_degradation
            )
            ** (year - 1)
        )

        offset_energy = min(
            generation,
            annual_consumption_kwh
        )

        savings = (
            offset_energy
            * tariff_rs_kwh
        )

        opex = (
            net_capex
            * annual_opex_fraction
        )

        net_cashflow = (
            savings - opex
        )

        annual_savings.append(
            net_cashflow
        )

        cashflows.append(
            net_cashflow
        )

    first_year_savings = max(
        annual_savings[0],
        0
    )

    if first_year_savings > 0:
        payback_years = (
            net_capex
            / first_year_savings
        )
    else:
        payback_years = 99.0

    irr_pct = calculate_irr(
        cashflows
    )

    total_savings = sum(
        annual_savings
    )

    return {
        "gross_capex_rs":
            float(gross_capex),

        "net_capex_rs":
            float(net_capex),

        "annual_solar_savings_rs":
            float(first_year_savings),

        "lifetime_net_cashflow_rs":
            float(total_savings),

        "payback_years":
            float(payback_years),

        "irr_pct":
            float(irr_pct),

        "cashflows":
            cashflows
    }


def calculate_outage_resilience_value(
    outage_hours: float,
    critical_load_kw: float,
    interruption_cost_rs_kwh: float = 40
):

    outage_energy = (
        outage_hours
        * critical_load_kw
    )

    resilience_value = (
        outage_energy
        * interruption_cost_rs_kwh
    )

    return {
        "outage_energy_kwh":
            float(outage_energy),

        "resilience_value_rs":
            float(resilience_value)
    }


# ---- merged from backend/app/engines/subsidy_engine.py ----
"""
Subsidy + tax-benefit engine.

Residential  -> PM Surya Ghar Muft Bijli Yojana (CFA slab).
C&I          -> Accelerated Depreciation (Income Tax Act) tax shield.

All rates are config-driven so a policy revision is a data change, not a
code change. Values below are the MNRE CFA structure in force for the
MVP; confirm against the current MNRE office memorandum before a real
disbursement, and override via SubsidyConfig if it has moved.
"""






@dataclass
class SubsidyConfig:
    # PM Surya Ghar central financial assistance (residential only)
    psg_rate_first_2kw_rs: float = 30_000.0
    psg_rate_third_kw_rs: float = 18_000.0
    psg_cap_rs: float = 78_000.0
    psg_max_eligible_kw: float = 3.0

    # Group housing society / resident welfare association common facilities
    ghs_rate_rs_per_kw: float = 18_000.0
    ghs_cap_kw: float = 500.0

    # Optional state top-up, keyed by state name (upper case)
    state_topup_rs_per_kw: dict[str, float] = field(default_factory=dict)
    state_topup_cap_rs: dict[str, float] = field(default_factory=dict)

    # Accelerated depreciation (C&I)
    ad_rate_year1: float = 0.40          # Appendix I, renewable devices
    ad_additional_year1: float = 0.20    # sec 32(1)(iia), manufacturing only
    effective_tax_rate: float = 0.2517   # 22% + surcharge + cess
    ad_half_rate_if_under_180_days: bool = True


DEFAULT_SUBSIDY_CONFIG = SubsidyConfig()


def residential_subsidy(
    capacity_kw: float,
    state: str | None = None,
    is_group_housing: bool = False,
    config: SubsidyConfig = DEFAULT_SUBSIDY_CONFIG,
) -> dict:
    """
    PM Surya Ghar CFA for an individual residential rooftop.

    Slab structure: flat rate for the first 2 kW, a lower rate for the
    3rd kW, hard cap thereafter. A 10 kW home system draws exactly the
    same CFA as a 3 kW one -- which is precisely why residential sizing
    should not chase roof area.
    """
    capacity_kw = max(0.0, float(capacity_kw))

    if is_group_housing:
        eligible_kw = min(capacity_kw, config.ghs_cap_kw)
        central = eligible_kw * config.ghs_rate_rs_per_kw
        basis = "group_housing_common_facility"
    else:
        eligible_kw = min(capacity_kw, config.psg_max_eligible_kw)
        first = min(eligible_kw, 2.0) * config.psg_rate_first_2kw_rs
        third = max(0.0, eligible_kw - 2.0) * config.psg_rate_third_kw_rs
        central = min(first + third, config.psg_cap_rs)
        basis = "pm_surya_ghar_individual"

    key = (state or "").strip().upper()
    topup_rate = config.state_topup_rs_per_kw.get(key, 0.0)
    topup_cap = config.state_topup_cap_rs.get(key)
    state_topup = eligible_kw * topup_rate
    if topup_cap is not None:
        state_topup = min(state_topup, topup_cap)

    total = central + state_topup

    return {
        "scheme": basis,
        "eligible_capacity_kw": round(eligible_kw, 3),
        "central_subsidy_rs": round(central, 2),
        "state_subsidy_rs": round(state_topup, 2),
        "total_subsidy_rs": round(total, 2),
        "capacity_above_subsidy_cap_kw": round(
            max(0.0, capacity_kw - eligible_kw), 3
        ),
        "notes": (
            "CFA is capped; capacity beyond the cap carries no subsidy."
            if capacity_kw > eligible_kw
            else "Full system capacity is within the subsidy cap."
        ),
    }


def accelerated_depreciation_benefit(
    gross_capex_rs: float,
    commissioned_within_180_days: bool = True,
    is_manufacturing: bool = False,
    config: SubsidyConfig = DEFAULT_SUBSIDY_CONFIG,
) -> dict:
    """
    Year-1 tax shield from accelerated depreciation on a C&I rooftop asset.

    This is not a cash grant. It is a reduction in year-1 tax outgo, and it
    only has value if the entity is actually profitable and paying tax --
    so we return it as a separate line, never netted into CAPEX silently.
    """
    gross_capex_rs = max(0.0, float(gross_capex_rs))

    rate = config.ad_rate_year1
    if is_manufacturing:
        rate += config.ad_additional_year1

    if not commissioned_within_180_days and config.ad_half_rate_if_under_180_days:
        rate = rate / 2.0
        timing_note = (
            "Asset in use under 180 days in the financial year: "
            "year-1 depreciation restricted to half rate."
        )
    else:
        timing_note = "Full year-1 depreciation rate applied."

    depreciation_base = gross_capex_rs * rate
    tax_shield = depreciation_base * config.effective_tax_rate

    return {
        "applicable": gross_capex_rs > 0,
        "year1_depreciation_rate": round(rate, 4),
        "year1_depreciation_rs": round(depreciation_base, 2),
        "effective_tax_rate": config.effective_tax_rate,
        "year1_tax_shield_rs": round(tax_shield, 2),
        "effective_capex_after_ad_rs": round(gross_capex_rs - tax_shield, 2),
        "timing_note": timing_note,
        "caveat": (
            "Tax shield realisable only against taxable profits. "
            "Confirm with the entity's tax position before quoting."
        ),
    }


def resolve_incentives(
    segment: str,
    capacity_kw: float,
    gross_capex_rs: float,
    state: str | None = None,
    is_group_housing: bool = False,
    is_manufacturing: bool = False,
    commissioned_within_180_days: bool = True,
    config: SubsidyConfig = DEFAULT_SUBSIDY_CONFIG,
) -> dict:
    """
    Single entry point. Residential gets a capex-reducing grant; C&I gets a
    tax shield that does not reduce the financed principal.
    """
    segment = (segment or "residential").lower()

    if segment == "residential":
        subsidy = residential_subsidy(
            capacity_kw, state, is_group_housing, config
        )
        return {
            "segment": segment,
            "incentive_type": "capex_subsidy",
            "capex_reduction_rs": subsidy["total_subsidy_rs"],
            "year1_tax_shield_rs": 0.0,
            "subsidy": subsidy,
            "accelerated_depreciation": None,
        }

    ad = accelerated_depreciation_benefit(
        gross_capex_rs, commissioned_within_180_days, is_manufacturing, config
    )
    return {
        "segment": segment,
        "incentive_type": "accelerated_depreciation",
        "capex_reduction_rs": 0.0,
        "year1_tax_shield_rs": ad["year1_tax_shield_rs"],
        "subsidy": None,
        "accelerated_depreciation": ad,
    }


# ---- merged from backend/app/engines/offer_engine.py ----
"""
Instant offer construction.

Turns a qualified lead into the four numbers a buyer actually decides on:
  system size, subsidy, indicative EMI, and monthly savings NET of EMI.

For SME/C&I it additionally returns a CAPEX-vs-OPEX(RESCO) comparison and
the accelerated-depreciation impact, because a plant manager does not buy
on payback -- they buy on whether it clears the credit committee.
"""
















@dataclass
class OfferAssumptions:
    # D2. None means read the one segment-keyed home, capex_per_kw(). An
    # explicit number still overrides it for a sensitivity run.
    capex_per_kw_rs: float | None = None
    loan_rate: float = 0.105
    loan_years: int = 7
    loan_ltv: float = 0.80              # lender funds 80% of net capex
    annual_degradation: float = AGEING_PER_YEAR
    annual_opex_fraction: float = 0.01  # of GROSS capex, not net
    lifetime_years: int = 25
    tariff_escalation: float = 0.03     # discom tariffs do not stay still

    # Net metering / net billing. Both the credit rate and the credit cap are
    # ASSUMPTION. A state's actual order fixes the rate, the cap, the true-up
    # and the settlement period, and it must be checked before a quote is
    # signed. The common annual-netting design credits the surplus only up to
    # the customer's own annual consumption; anything beyond that earns zero.
    export_credit_rs_kwh: float | None = None    # None -> retail tariff
    export_credit_cap_kwh: float | None = None   # None -> own annual consumption

    # OPEX / RESCO route (C&I)
    ppa_tariff_rs_kwh: float = 4.75
    ppa_escalation: float = 0.02
    ppa_years: int = 25

    # Sizing
    residential_sizing_headroom: float = 1.10   # slight oversizing vs consumption
    ci_sizing_headroom: float = 0.90            # C&I sized under load to avoid export


def recommend_capacity_kw(
    segment: str,
    annual_consumption_kwh: float,
    roof_capacity_kw: float,
    sanctioned_load_kw: float | None,
    specific_yield_kwh_per_kw: float,
    assumptions: OfferAssumptions = OfferAssumptions(),
) -> dict:
    """
    Recommended size is the binding minimum of three constraints:
    roof, consumption, and sanctioned load. Most quotes in the market
    ignore the third and get rejected at the discom feasibility stage.
    """
    specific_yield = max(1.0, float(specific_yield_kwh_per_kw))

    headroom = (
        assumptions.residential_sizing_headroom
        if segment == "residential"
        else assumptions.ci_sizing_headroom
    )
    consumption_limited_kw = (
        annual_consumption_kwh / specific_yield
    ) * headroom

    constraints = {
        "roof_limited_kw": round(float(roof_capacity_kw), 2),
        "consumption_limited_kw": round(consumption_limited_kw, 2),
    }

    candidates = [float(roof_capacity_kw), consumption_limited_kw]

    if sanctioned_load_kw and sanctioned_load_kw > 0:
        # Most state regulations cap rooftop PV at the sanctioned load.
        constraints["sanctioned_load_limited_kw"] = round(
            float(sanctioned_load_kw), 2
        )
        candidates.append(float(sanctioned_load_kw))

    recommended = max(0.0, min(candidates))
    binding = min(constraints, key=lambda k: constraints[k])

    return {
        "recommended_capacity_kw": round(recommended, 2),
        "binding_constraint": binding,
        "constraints": constraints,
    }


def _annual_savings(
    generation_kwh: float,
    annual_consumption_kwh: float,
    tariff_rs_kwh: float,
    assumptions: OfferAssumptions,
) -> dict:
    """Self-consumption at retail, surplus credited only up to the cap.

    The export credit rate defaults to the retail tariff and the creditable
    export is capped at the customer's own annual consumption, the common
    annual-netting design. Surplus beyond the cap is exported at zero credit
    and reported separately, so an oversized system's savings stop scaling
    with its size. Both the rate and the cap are ASSUMPTION: a state's actual
    order must be checked before a quote is signed.
    """
    self_consumed = min(generation_kwh, annual_consumption_kwh)
    surplus = max(0.0, generation_kwh - annual_consumption_kwh)

    export_rate = (
        tariff_rs_kwh
        if assumptions.export_credit_rs_kwh is None
        else assumptions.export_credit_rs_kwh
    )
    credit_cap = (
        annual_consumption_kwh
        if assumptions.export_credit_cap_kwh is None
        else assumptions.export_credit_cap_kwh
    )

    credited_export = min(surplus, credit_cap)
    zero_credit_surplus = surplus - credited_export

    return {
        "self_consumed_kwh": self_consumed,
        "exported_kwh": credited_export,
        "zero_credit_surplus_kwh": zero_credit_surplus,
        "export_credit_rate_rs_kwh": export_rate,
        "export_credit_cap_kwh": credit_cap,
        "savings_rs": (
            self_consumed * tariff_rs_kwh + credited_export * export_rate
        ),
    }


def build_capex_offer(
    segment: str,
    capacity_kw: float,
    annual_generation_kwh: float,
    annual_consumption_kwh: float,
    tariff_rs_kwh: float,
    state: str | None = None,
    is_group_housing: bool = False,
    is_manufacturing: bool = False,
    assumptions: OfferAssumptions = OfferAssumptions(),
    subsidy_config: SubsidyConfig = DEFAULT_SUBSIDY_CONFIG,
) -> dict:
    # D2. Capex per kW has one home and is keyed by segment.
    rate = assumptions.capex_per_kw_rs
    if rate is None:
        rate = capex_per_kw(segment)
    gross_capex = capacity_kw * rate

    incentives = resolve_incentives(
        segment=segment,
        capacity_kw=capacity_kw,
        gross_capex_rs=gross_capex,
        state=state,
        is_group_housing=is_group_housing,
        is_manufacturing=is_manufacturing,
        config=subsidy_config,
    )

    net_capex = max(0.0, gross_capex - incentives["capex_reduction_rs"])
    financed = net_capex * assumptions.loan_ltv
    down_payment = net_capex - financed

    monthly_emi = calculate_emi(
        financed, assumptions.loan_rate, assumptions.loan_years
    )

    year1 = _annual_savings(
        annual_generation_kwh, annual_consumption_kwh,
        tariff_rs_kwh, assumptions,
    )
    year1_savings = year1["savings_rs"]
    monthly_savings = year1_savings / 12.0

    # THE closing number.
    net_monthly_benefit = monthly_savings - monthly_emi

    cashflows = [-down_payment]
    cumulative = -down_payment
    payback_years = None

    for year in range(1, assumptions.lifetime_years + 1):
        generation = annual_generation_kwh * (
            (1 - assumptions.annual_degradation) ** (year - 1)
        )
        tariff = tariff_rs_kwh * ((1 + assumptions.tariff_escalation) ** (year - 1))
        savings = _annual_savings(
            generation, annual_consumption_kwh, tariff, assumptions
        )["savings_rs"]

        opex = gross_capex * assumptions.annual_opex_fraction
        debt_service = monthly_emi * 12 if year <= assumptions.loan_years else 0.0

        net = savings - opex - debt_service
        cashflows.append(net)

        if payback_years is None:
            previous = cumulative
            cumulative += net
            if cumulative >= 0 and net > 0:
                payback_years = (year - 1) + (-previous / net)

    if payback_years is None:
        payback_years = 99.0

    irr_pct = calculate_irr(cashflows)

    # Simple payback on the full net capex -- the number used for SLA
    # screening and comparable across leads regardless of gearing.
    year1_opex = gross_capex * assumptions.annual_opex_fraction
    year1_net = year1_savings - year1_opex
    simple_payback = (net_capex / year1_net) if year1_net > 0 else 99.0

    return {
        "mode": "capex",
        "capacity_kw": round(capacity_kw, 2),
        "gross_capex_rs": round(gross_capex, 2),
        "subsidy_rs": round(incentives["capex_reduction_rs"], 2),
        "net_capex_rs": round(net_capex, 2),
        "down_payment_rs": round(down_payment, 2),
        "financed_amount_rs": round(financed, 2),
        "loan_rate_pct": round(assumptions.loan_rate * 100, 2),
        "loan_tenure_years": assumptions.loan_years,
        "monthly_emi_rs": round(monthly_emi, 2),
        "annual_generation_kwh": round(annual_generation_kwh, 1),
        "self_consumed_kwh": round(year1["self_consumed_kwh"], 1),
        "exported_kwh": round(year1["exported_kwh"], 1),
        "zero_credit_surplus_kwh": round(
            year1["zero_credit_surplus_kwh"], 1
        ),
        "export_credit_rate_rs_kwh": round(
            year1["export_credit_rate_rs_kwh"], 4
        ),
        "export_credit_cap_kwh": round(year1["export_credit_cap_kwh"], 1),
        "monthly_savings_rs": round(monthly_savings, 2),
        "net_monthly_benefit_rs": round(net_monthly_benefit, 2),
        "cash_positive_from_day_one": net_monthly_benefit >= 0,
        "annual_savings_rs": round(year1_savings, 2),
        "payback_years": round(min(float(simple_payback), 99.0), 2),
        "equity_payback_years": round(float(payback_years), 2),
        "payback_basis": "simple payback on net capex after subsidy",
        "irr_pct": round(float(irr_pct), 2),
        "incentives": incentives,
    }


def build_opex_offer(
    capacity_kw: float,
    annual_generation_kwh: float,
    annual_consumption_kwh: float,
    tariff_rs_kwh: float,
    assumptions: OfferAssumptions = OfferAssumptions(),
) -> dict:
    """
    RESCO / OPEX: developer owns the asset, the SME signs a PPA and pays
    only for units consumed. Zero capex, zero balance-sheet impact, no AD
    benefit, and a lower but immediate saving.
    """
    total_savings = 0.0
    year1_savings = 0.0

    for year in range(1, assumptions.ppa_years + 1):
        generation = annual_generation_kwh * (
            (1 - assumptions.annual_degradation) ** (year - 1)
        )
        consumed = min(generation, annual_consumption_kwh)
        grid_tariff = tariff_rs_kwh * (
            (1 + assumptions.tariff_escalation) ** (year - 1)
        )
        ppa_tariff = assumptions.ppa_tariff_rs_kwh * (
            (1 + assumptions.ppa_escalation) ** (year - 1)
        )
        savings = consumed * max(0.0, grid_tariff - ppa_tariff)
        total_savings += savings
        if year == 1:
            year1_savings = savings

    return {
        "mode": "opex_resco",
        "capacity_kw": round(capacity_kw, 2),
        "upfront_investment_rs": 0.0,
        "ppa_tariff_rs_kwh": assumptions.ppa_tariff_rs_kwh,
        "ppa_escalation_pct": round(assumptions.ppa_escalation * 100, 2),
        "ppa_years": assumptions.ppa_years,
        "monthly_savings_rs": round(year1_savings / 12.0, 2),
        "net_monthly_benefit_rs": round(year1_savings / 12.0, 2),
        "annual_savings_rs": round(year1_savings, 2),
        "lifetime_savings_rs": round(total_savings, 2),
        "balance_sheet_impact": "none",
        "accelerated_depreciation_available": False,
    }


def build_offer(
    segment: str,
    capacity_kw: float,
    annual_generation_kwh: float,
    annual_consumption_kwh: float,
    tariff_rs_kwh: float,
    state: str | None = None,
    sanctioned_load_kw: float | None = None,
    is_group_housing: bool = False,
    is_manufacturing: bool = False,
    assumptions: OfferAssumptions = OfferAssumptions(),
    subsidy_config: SubsidyConfig = DEFAULT_SUBSIDY_CONFIG,
) -> dict:
    """
    Full instant offer. Residential gets the CAPEX case only; C&I gets both
    routes side by side plus a recommendation.
    """
    segment = (segment or "residential").lower()

    capex = build_capex_offer(
        segment, capacity_kw, annual_generation_kwh, annual_consumption_kwh,
        tariff_rs_kwh, state, is_group_housing, is_manufacturing,
        assumptions, subsidy_config,
    )

    offer = {
        "segment": segment,
        "capex_option": capex,
        "headline": _headline(segment, capex),
    }

    if segment != "residential":
        opex = build_opex_offer(
            capacity_kw, annual_generation_kwh,
            annual_consumption_kwh, tariff_rs_kwh, assumptions,
        )
        offer["opex_option"] = opex
        offer["comparison"] = _compare(capex, opex)

    return offer


def _headline(segment: str, capex: dict) -> dict:
    if segment == "residential":
        return {
            "system_size_kw": capex["capacity_kw"],
            "subsidy_rs": capex["subsidy_rs"],
            "monthly_emi_rs": capex["monthly_emi_rs"],
            "net_monthly_benefit_rs": capex["net_monthly_benefit_rs"],
            "payback_years": capex["payback_years"],
        }
    ad = capex["incentives"].get("accelerated_depreciation") or {}
    return {
        "system_size_kw": capex["capacity_kw"],
        "monthly_emi_rs": capex["monthly_emi_rs"],
        "net_monthly_benefit_rs": capex["net_monthly_benefit_rs"],
        "irr_pct": capex["irr_pct"],
        "payback_years": capex["payback_years"],
        "year1_tax_shield_rs": ad.get("year1_tax_shield_rs", 0.0),
    }


def _compare(capex: dict, opex: dict) -> dict:
    ad = capex["incentives"].get("accelerated_depreciation") or {}
    if capex["net_monthly_benefit_rs"] >= opex["net_monthly_benefit_rs"]:
        recommendation = "capex"
        rationale = (
            "CAPEX delivers a higher month-one net benefit and retains the "
            "asset plus the depreciation shield."
        )
    else:
        recommendation = "opex_resco"
        rationale = (
            "OPEX delivers a higher month-one net benefit with no upfront "
            "outlay -- preferable if capital is constrained or the credit "
            "committee will not clear the debt."
        )
    return {
        "recommendation": recommendation,
        "rationale": rationale,
        "capex_net_monthly_rs": capex["net_monthly_benefit_rs"],
        "opex_net_monthly_rs": opex["net_monthly_benefit_rs"],
        "capex_upfront_rs": capex["down_payment_rs"],
        "opex_upfront_rs": 0.0,
        "capex_year1_tax_shield_rs": ad.get("year1_tax_shield_rs", 0.0),
    }


# ---- merged from backend/app/providers/tariff.py ----
DATA_DIR = Path(__file__).resolve().parents[1] / "data"






class TariffProvider:

    def __init__(
        self,
        path=None
    ):

        # Resolve relative to this file, not the process working directory.
        # Previously a launch from anywhere but app/ silently fell back to
        # the hardcoded defaults below.
        self.path = Path(path) if path else DATA_DIR / "tariffs.json"

        self.discom_provider = (
            DiscomProvider()
        )

        self.data = self._load()

    def _load(self):

        if not self.path.exists():

            return {
                "default": {
                    "residential": {
                        "slabs": [
                            {
                                "upto": 50,
                                "rate": 4.75
                            },
                            {
                                "upto": 150,
                                "rate": 6.00
                            },
                            {
                                "upto": 300,
                                "rate": 7.00
                            },
                            {
                                "upto": 500,
                                "rate": 7.00
                            },
                            {
                                "upto": None,
                                "rate": 7.50
                            }
                        ],
                        "fixed_charge_rs": 0
                    },

                    "commercial": {
                        "slabs": [
                            {
                                "upto": 100,
                                "rate": 8.00
                            },
                            {
                                "upto": 500,
                                "rate": 9.00
                            },
                            {
                                "upto": None,
                                "rate": 10.00
                            }
                        ],
                        "fixed_charge_rs": 0
                    }
                }
            }

        return json.loads(
            self.path.read_text(
                encoding="utf-8"
            )
        )

    def resolve(
        self,
        latitude,
        longitude,
        segment
    ):

        discom = (
            self.discom_provider
            .resolve(
                latitude,
                longitude
            )
        )

        discom_name = (
            discom["discom"]
        )

        profile = (
            self.data
            .get(
                discom_name,
                self.data["default"]
            )
            .get(
                segment,
                self.data["default"][
                    "residential"
                ]
            )
        )

        representative_rate = (
            self._representative_rate(
                profile
            )
        )

        return {
            "discom":
                discom_name,

            "state":
                discom["state"],

            "segment":
                segment,

            "slabs":
                profile["slabs"],

            "fixed_charge_rs":
                profile.get(
                    "fixed_charge_rs",
                    0
                ),

            "representative_rate_rs_per_kwh":
                representative_rate,

            "source":
                profile.get(
                    "source",
                    "configured_tariff"
                ),

            "effective_date":
                profile.get(
                    "effective_date"
                ),

            "confidence":
                profile.get(
                    "confidence",
                    0.50
                )
        }

    def effective_rate(
        self,
        monthly_consumption_kwh,
        tariff
    ):
        """
        Blended Rs/kWh actually paid at this consumption level.

        Solar displaces units from the TOP of the slab stack, so the
        marginal rate is what savings should be valued at. A flat average
        of slab rates understates savings for anyone in an upper slab.
        """
        consumption = max(0.0, float(monthly_consumption_kwh))
        if consumption <= 0:
            return float(tariff.get("representative_rate_rs_per_kwh", 0))

        bill = self.bill(consumption, tariff)
        fixed = float(tariff.get("fixed_charge_rs", 0))
        return (bill - fixed) / consumption

    def marginal_rate(
        self,
        monthly_consumption_kwh,
        tariff
    ):
        """Rate of the slab the customer's last unit falls in."""
        consumption = max(0.0, float(monthly_consumption_kwh))
        previous = 0.0
        for slab in tariff["slabs"]:
            upper = slab.get("upto")
            if upper is None or consumption <= float(upper):
                return float(slab["rate"])
            previous = float(upper)
        return float(tariff["slabs"][-1]["rate"])

    def _representative_rate(
        self,
        profile
    ):

        slabs = profile[
            "slabs"
        ]

        finite_rates = [
            float(
                slab["rate"]
            )
            for slab in slabs
            if slab.get("rate") is not None
        ]

        if not finite_rates:
            return 0.0

        # D6. Report the marginal rate, the rate of the slab the last unit
        # falls in, not a silent average across the slabs. For a residential
        # household above 500 kWh that is the top slab, 7.50.
        return finite_rates[-1]

    def bill(
        self,
        monthly_consumption_kwh,
        tariff
    ):

        remaining = max(
            0,
            monthly_consumption_kwh
        )

        previous_limit = 0
        energy_charge = 0

        for slab in tariff[
            "slabs"
        ]:

            upper = slab.get(
                "upto"
            )

            rate = float(
                slab["rate"]
            )

            if upper is None:

                quantity = remaining

            else:

                quantity = min(
                    remaining,
                    max(
                        0,
                        upper
                        - previous_limit
                    )
                )

            energy_charge += (
                quantity * rate
            )

            remaining -= quantity

            if remaining <= 0:
                break

            if upper is not None:
                previous_limit = (
                    upper
                )

        return (
            energy_charge
            + float(
                tariff.get(
                    "fixed_charge_rs",
                    0
                )
            )
        )


# ---- merged from backend/app/providers/discom.py ----
class DiscomProvider:

    def __init__(self):

        self.regions = [
            {
                "name": "JVVNL",
                "state": "Rajasthan",
                "lat_min": 24.0,
                "lat_max": 28.5,
                "lon_min": 74.5,
                "lon_max": 78.5
            },
            {
                "name": "AVVNL",
                "state": "Rajasthan",
                "lat_min": 24.0,
                "lat_max": 28.5,
                "lon_min": 72.0,
                "lon_max": 76.0
            },
            {
                "name": "JDVVNL",
                "state": "Rajasthan",
                "lat_min": 26.0,
                "lat_max": 30.5,
                "lon_min": 70.0,
                "lon_max": 75.5
            }
        ]

    def resolve(
        self,
        latitude: float,
        longitude: float
    ):

        for region in self.regions:

            if (
                region["lat_min"]
                <= latitude
                <= region["lat_max"]
                and
                region["lon_min"]
                <= longitude
                <= region["lon_max"]
            ):

                return {
                    "discom":
                        region["name"],

                    "state":
                        region["state"],

                    "source":
                        "configured_boundary",

                    "confidence":
                        0.65
                }

        return {
            "discom":
                "UNKNOWN",

            "state":
                "UNKNOWN",

            "source":
                "unresolved",

            "confidence":
                0.0
        }
