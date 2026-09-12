from __future__ import annotations

import math
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    FastAPI,
    HTTPException,
    Query,
    Request,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

from api.schemas import (
    AnalysisRequest,
    CandidateFileIngestRequest,
    CandidateIngestRequest,
    FinancingRequest,
    HeatmapRequest,
    LeadEvent,
    LeadListRequest,
    LeadScoreRequest,
    PartnerRouteRequest,
    PolicyLearnRequest,
    QualificationUpdate,
    ScoreAdjustmentRequest,
    SimulateMessageRequest,
    SolarAnalysisRequest,
    WhatsAppQualificationMessage,
    WhatsAppWebhookEvent,
)
from core import geometry as heatmap_engine
from core.decide import (
    calculate_financing_score,
    calculate_propensity_score,
    calculate_solar_score,
    determine_routing_class,
    evaluate_sla,
)
from core.economics import (
    OfferAssumptions,
    TariffProvider,
    build_offer,
    calculate_emi,
    calculate_outage_resilience_value,
    calculate_project_economics,
    capex_per_kw,
    recommend_capacity_kw,
    resolve_incentives,
)
from core.geometry import load_candidates
from core.resource import SolarResourceProvider
from core.resource import analyze as analyze_solar
from core.sizing import TARGET_AREA
from flow import funnel as whatsapp_flow
from flow import route as partner_engine
from flow import store
from flow import track as learning_engine
from flow import track as tracking_engine
from flow.funnel import get_client, parse_webhook, verify_signature
from flow.ingest import (
    ALIASES,
    INDUSTRIAL_POI,
    SEGMENT_MAP,
    ReliabilityProvider,
    get_ingestor,
    load_target_universe,
)
from flow.track import PolicyLearner, evaluate_event


# BRIEF 0009. The built product site. `npm run build` writes frontend/dist,
# and mounting it here is what lets one uvicorn process serve the whole
# product at one origin, with no CORS and no second process. The guard keeps
# the API importable before the first build, including inside the test suite.
FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"


# ---- merged from backend/app/engines/lead_engine.py ----
class LeadEngine:

    def __init__(self):

        self.solar_resource = (
            SolarResourceProvider()
        )

        self.tariff_provider = (
            TariffProvider()
        )

        self.reliability_provider = (
            ReliabilityProvider()
        )

        self.policy_learner = (
            PolicyLearner()
        )

    def analyze(
        self,
        request
    ):

        buildings, metric_crs = (
            load_candidates(
                request.building_source,
                request.latitude,
                request.longitude,
                request.radius_m,
                request.max_buildings
            )
        )

        resource = (
            self.solar_resource.get(
                request.latitude,
                request.longitude,
                request.data_mode
            )
        )

        tariff = (
            self.tariff_provider.resolve(
                request.latitude,
                request.longitude,
                request.customer.segment
            )
        )

        reliability = (
            self.reliability_provider.resolve(
                request.latitude,
                request.longitude
            )
        )

        solar_results, optimum = (
            analyze_solar(
                buildings,
                request.latitude,
                request.longitude,
                resource,
                request.detail_top_n
            )
        )

        reliability_score = self._reliability_score(
            reliability
        )

        results = []

        annual_consumption = (
            request.customer
            .monthly_consumption_kwh
            * 12
        )

        monthly_bill = (
            self.tariff_provider.bill(
                request.customer
                .monthly_consumption_kwh,
                tariff
            )
        )

        annual_bill = (
            monthly_bill * 12
        )

        for _, solar in (
            solar_results.iterrows()
        ):

            # Value displaced units at the marginal slab rate, not the
            # flat average of all slabs -- solar eats the top slab first.
            tariff_rate = float(
                self.tariff_provider.marginal_rate(
                    request.customer
                    .monthly_consumption_kwh,
                    tariff
                )
            )

            incentives = resolve_incentives(
                segment=request.customer.segment,
                capacity_kw=float(
                    solar["pv_capacity_kw"]
                ),
                gross_capex_rs=float(
                    solar["pv_capacity_kw"]
                ) * capex_per_kw(request.customer.segment),
                state=tariff.get("state"),
                is_manufacturing=(
                    request.customer.segment
                    == "industrial"
                )
            )

            economics = (
                calculate_project_economics(
                    capacity_kw=float(
                        solar[
                            "pv_capacity_kw"
                        ]
                    ),

                    annual_generation_kwh=float(
                        solar[
                            "annual_pv_generation_kwh"
                        ]
                    ),

                    annual_consumption_kwh=(
                        annual_consumption
                    ),

                    tariff_rs_kwh=(
                        tariff_rate
                    ),

                    segment=(
                        request.customer.segment
                    ),

                    # D2. The one segment-keyed capex per kW home.
                    capex_per_kw_inr=capex_per_kw(
                        request.customer.segment
                    ),

                    # Previously read tariff["subsidy_rs"], a key that
                    # exists in no tariff record -- so every residential
                    # lead was modelled at full, unsubsidised capex.
                    subsidy_rs=float(
                        incentives[
                            "capex_reduction_rs"
                        ]
                    )
                )
            )

            emi_monthly = (
                calculate_emi(
                    economics[
                        "net_capex_rs"
                    ],
                    0.105,
                    7
                )
            )

            annual_emi = (
                emi_monthly * 12
            )

            critical_load = (
                request.customer
                .critical_load_kw
            )

            if critical_load is None:

                critical_load = min(
                    request.customer
                    .sanctioned_load_kw,

                    max(
                        1,
                        float(
                            solar[
                                "pv_capacity_kw"
                            ]
                        ) * 0.5
                    )
                )

            outage_hours = float(
                reliability.get(
                    "saidi_hours_per_customer_year",
                    0
                )
            )

            resilience = (
                calculate_outage_resilience_value(
                    outage_hours,
                    critical_load
                )
            )

            solar_score = (
                calculate_solar_score(
                    annual_irradiation_kwh_m2=float(
                        solar[
                            "annual_solar_irradiation_kwh_m2"
                        ]
                    ),

                    direct_sun_hours_year=float(
                        solar[
                            "direct_sun_hours_year"
                        ]
                    ),

                    shading_loss_pct=float(
                        solar[
                            "annual_shading_loss_pct"
                        ]
                    ),

                    usable_roof_area_m2=float(
                        solar[
                            "usable_roof_area_m2"
                        ]
                    ),

                    tariff_rs_kwh=tariff_rate,

                    grid_reliability_score=(
                        reliability_score
                    )
                )
            )

            propensity_score = (
                calculate_propensity_score(
                    solar_score=solar_score,

                    payback_years=economics[
                        "payback_years"
                    ],

                    irr_pct=economics[
                        "irr_pct"
                    ],

                    tariff_rs_kwh=tariff_rate,

                    outage_hours=outage_hours,

                    owned_roof=(
                        request.customer
                        .owned_roof
                    ),

                    bill_count=(
                        request.customer
                        .bill_count
                    ),

                    roof_photo_uploaded=(
                        request.customer
                        .roof_photo_uploaded
                    ),

                    sla=request.sla
                )
            )

            financing_score, financing_reasons = (
                calculate_financing_score(
                    gst_registered=(
                        request.customer
                        .gst_registered
                    ),

                    business_vintage_years=(
                        request.customer
                        .business_vintage_years
                    ),

                    credit_score=(
                        request.customer
                        .credit_score
                    ),

                    owned_roof=(
                        request.customer
                        .owned_roof
                    ),

                    bill_count=(
                        request.customer
                        .bill_count
                    )
                )
            )

            routing_class = (
                determine_routing_class(
                    propensity_score,
                    financing_score
                )
            )

            sla_result = (
                evaluate_sla(
                    propensity_score,
                    financing_score,
                    solar_score,
                    economics[
                        "payback_years"
                    ],
                    request.sla
                )
            )

            reasons = []

            if solar_score >= (
                request.sla
                .minimum_solar_score
            ):
                reasons.append(
                    "solar viability clears SLA"
                )
            else:
                reasons.append(
                    "solar viability below SLA"
                )

            if economics[
                "payback_years"
            ] <= request.sla.max_payback_years:
                reasons.append(
                    "payback clears SLA"
                )
            else:
                reasons.append(
                    "payback exceeds SLA"
                )

            if float(
                solar[
                    "annual_shading_loss_pct"
                ]
            ) <= 20:
                reasons.append(
                    "shading within screening tolerance"
                )
            else:
                reasons.append(
                    "high shading"
                )

            if outage_hours >= (
                request.sla
                .outage_hours_opportunity
            ):
                reasons.append(
                    "grid disruption creates resilience opportunity"
                )

            reasons.extend(
                financing_reasons[:3]
            )

            result = {
                "building_uid":
                    solar["building_uid"],

                "latitude":
                    float(
                        solar["latitude"]
                    )
                    if solar.get("latitude")
                    is not None
                    else None,

                "longitude":
                    float(
                        solar["longitude"]
                    )
                    if solar.get("longitude")
                    is not None
                    else None,

                "building_class":
                    solar["building_class"],

                "footprint_area_m2":
                    float(
                        solar[
                            "footprint_area_m2"
                        ]
                    ),

                "height_m":
                    float(
                        solar["height_m"]
                    ),

                "height_source":
                    solar[
                        "height_source"
                    ],

                "usable_roof_area_m2":
                    float(
                        solar[
                            "usable_roof_area_m2"
                        ]
                    ),

                "pv_capacity_kw":
                    float(
                        solar[
                            "pv_capacity_kw"
                        ]
                    ),

                "optimal_panel_tilt_deg":
                    float(
                        solar[
                            "optimal_panel_tilt_deg"
                        ]
                    ),

                "optimal_panel_azimuth_deg":
                    float(
                        solar[
                            "optimal_panel_azimuth_deg"
                        ]
                    ),

                "annual_solar_irradiation_kwh_m2":
                    float(
                        solar[
                            "annual_solar_irradiation_kwh_m2"
                        ]
                    ),

                "direct_sun_hours_year":
                    float(
                        solar[
                            "direct_sun_hours_year"
                        ]
                    ),

                "annual_shading_loss_pct":
                    float(
                        solar[
                            "annual_shading_loss_pct"
                        ]
                    ),

                "annual_pv_generation_kwh":
                    float(
                        solar[
                            "annual_pv_generation_kwh"
                        ]
                    ),

                "shadow_method":
                    solar[
                        "shadow_method"
                    ],

                "shading_basis":
                    solar[
                        "shadow_method"
                    ],

                "derate":
                    solar[
                        "derate"
                    ] if "derate" in solar
                    else None,

                "discom":
                    tariff["discom"],

                "tariff_source":
                    tariff["source"],

                "tariff_rs_kwh":
                    tariff_rate,

                "monthly_bill_rs":
                    float(
                        monthly_bill
                    ),

                "annual_bill_rs":
                    float(
                        annual_bill
                    ),

                "annual_solar_savings_rs":
                    float(
                        economics[
                            "annual_solar_savings_rs"
                        ]
                    ),

                "gross_capex_rs":
                    float(
                        economics[
                            "gross_capex_rs"
                        ]
                    ),

                "net_capex_rs":
                    float(
                        economics[
                            "net_capex_rs"
                        ]
                    ),

                "annual_emi_rs":
                    float(
                        annual_emi
                    ),

                "monthly_emi_rs":
                    float(
                        emi_monthly
                    ),

                "subsidy_rs":
                    float(
                        incentives[
                            "capex_reduction_rs"
                        ]
                    ),

                "year1_tax_shield_rs":
                    float(
                        incentives[
                            "year1_tax_shield_rs"
                        ]
                    ),

                "incentives":
                    incentives,

                # The number that closes the sale.
                "net_monthly_benefit_rs":
                    float(
                        economics[
                            "annual_solar_savings_rs"
                        ] / 12.0
                        - emi_monthly
                    ),

                "payback_years":
                    float(
                        economics[
                            "payback_years"
                        ]
                    ),

                "irr_pct":
                    float(
                        economics[
                            "irr_pct"
                        ]
                    ),

                "saifi":
                    reliability.get(
                        "saifi"
                    ),

                "saidi_hours_per_customer_year":
                    outage_hours,

                "outage_hours":
                    outage_hours,

                "reliability_source":
                    reliability.get(
                        "source"
                    ),

                "reliability_spatial_level":
                    reliability.get(
                        "spatial_level"
                    ),

                "outage_energy_kwh":
                    resilience[
                        "outage_energy_kwh"
                    ],

                "resilience_value_rs":
                    resilience[
                        "resilience_value_rs"
                    ],

                "solar_score":
                    solar_score,

                "propensity_score":
                    propensity_score,

                "financing_score":
                    financing_score,

                "routing_class":
                    routing_class,

                "sla_eligible":
                    sla_result[
                        "eligible"
                    ],

                "sla_failed_conditions":
                    sla_result[
                        "failed_conditions"
                    ],

                "reasons":
                    reasons,

                "qualification": {
                    "owned_roof":
                        request.customer
                        .owned_roof,

                    "sanctioned_load_kw":
                        request.customer
                        .sanctioned_load_kw,

                    "monthly_consumption_kwh":
                        request.customer
                        .monthly_consumption_kwh,

                    "bill_count":
                        request.customer
                        .bill_count,

                    "roof_photo_uploaded":
                        request.customer
                        .roof_photo_uploaded
                }
            }

            results.append(
                result
            )

        results.sort(
            key=lambda item: (
                item["sla_eligible"],
                item["propensity_score"],
                item["financing_score"],
                item["solar_score"]
            ),
            reverse=True
        )

        return {
            "analysis": {
                "latitude":
                    request.latitude,

                "longitude":
                    request.longitude,

                "radius_m":
                    request.radius_m,

                "candidate_count":
                    len(results),

                "metric_crs":
                    metric_crs,

                "solar_resource":
                    resource,

                "optimum":
                    optimum,

                "tariff":
                    tariff,

                "reliability":
                    reliability,

                "policy":
                    self.policy_learner
                    .calibrate_sla(
                        request.sla
                    )
            },

            "leads":
                results
        }

    def _reliability_score(
        self,
        reliability
    ):
        """
        Named "reliability" but deliberately increasing in SAIDI: a worse
        grid raises willingness to pay for rooftop solar. Treat it as an
        outage-opportunity score, not grid quality.
        """

        saidi = reliability.get(
            "saidi_hours_per_customer_year"
        )

        if saidi is None:
            return 50.0

        score = min(
            100,
            float(saidi) * 5
        )

        return score


# ---- merged from backend/app/routers/whatsapp.py ----
"""
WhatsApp, partner routing and analytics endpoints.

Kept in a whatsapp_router so main.py stays a thin composition root.
"""





















whatsapp_router = APIRouter(prefix="/api/v1", tags=["whatsapp"])

VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "raah-verify")
APP_SECRET = os.getenv("WHATSAPP_APP_SECRET", "")


# --------------------------- webhook ---------------------------------

@whatsapp_router.get("/webhooks/whatsapp", response_class=PlainTextResponse)
async def verify_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
):
    """
    Meta's subscription handshake. These arrive as QUERY parameters, and
    Meta expects the raw challenge string echoed back as plain text -- not
    JSON, or the subscription silently fails to verify.
    """
    if hub_mode == "subscribe" and hub_verify_token == VERIFY_TOKEN:
        return PlainTextResponse(content=hub_challenge or "")
    raise HTTPException(status_code=403, detail="verification failed")


@whatsapp_router.post("/webhooks/whatsapp")
async def receive_webhook(request: Request, background: BackgroundTasks):
    raw = await request.body()

    if not verify_signature(
        APP_SECRET, raw, request.headers.get("X-Hub-Signature-256")
    ):
        raise HTTPException(status_code=401, detail="invalid signature")

    payload = await request.json()
    events = parse_webhook(payload)

    # Meta expects a 200 within seconds and retries otherwise, so the
    # actual work happens after the response is returned.
    background.add_task(_process_events, events)

    return {"status": "received", "event_count": len(events)}


def _process_events(events: list[dict]) -> None:
    client = get_client()

    for event in events:
        if event.get("kind") == "status":
            store.record_event(
                f"whatsapp_{event.get('status')}",
                phone=event.get("phone"),
                payload={"message_id": event.get("message_id")},
            )
            continue

        phone = event.get("phone")
        if not phone:
            continue

        message_id = event.get("message_id")
        if message_id and store.already_processed(message_id):
            continue

        store.log_message(phone, "inbound", event.get("text"), message_id)

        media_url = None
        if event.get("media_id"):
            media_url = client.download_media(event["media_id"])

        reply = whatsapp_flow.handle_message(
            phone=phone,
            text=event.get("text"),
            media_url=media_url,
            media_type=event.get("media_type"),
        )

        for body in reply.messages:
            client.send_text(phone, body)


@whatsapp_router.post("/whatsapp/simulate")
async def simulate(request: SimulateMessageRequest):
    """
    Drive the flow without a WhatsApp account. Same code path the webhook
    uses, so a demo proves the real funnel rather than a mock of it.
    """
    reply = whatsapp_flow.handle_message(
        phone=request.phone,
        text=request.text,
        media_url=request.media_url,
        media_type=request.media_type,
    )
    return {
        "phone": request.phone,
        "state": reply.state,
        "lead_id": reply.lead_id,
        "terminal": reply.terminal,
        "messages": reply.messages,
    }


@whatsapp_router.get("/whatsapp/session/{phone}")
async def get_session(phone: str):
    session = store.get_session(phone)
    if not session:
        raise HTTPException(status_code=404, detail="no active session")
    return session


@whatsapp_router.delete("/whatsapp/session/{phone}")
async def reset_session(phone: str):
    store.delete_session(phone)
    return {"status": "reset", "phone": phone}


@whatsapp_router.get("/whatsapp/transcript/{phone}")
async def transcript(phone: str, limit: int = 100):
    conn = store._connect()
    try:
        rows = conn.execute(
            "SELECT direction, body, created_at FROM messages"
            " WHERE phone=? ORDER BY id ASC LIMIT ?",
            (phone, limit),
        ).fetchall()
        return {
            "phone": phone,
            "messages": [dict(r) for r in rows],
        }
    finally:
        conn.close()


# --------------------------- partners --------------------------------

@whatsapp_router.get("/partners")
async def list_partners():
    registry = partner_engine.get_registry()
    return {
        "count": len(registry.partners),
        "partners": [p.__dict__ for p in registry.partners],
    }


@whatsapp_router.post("/partners/reload")
async def reload_partners():
    partner_engine.get_registry().reload()
    return {"status": "reloaded"}


@whatsapp_router.post("/partners/route")
async def route(request: PartnerRouteRequest):
    lead = store.get_lead(request.lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="lead not found")

    result = partner_engine.route_lead(
        lead_id=request.lead_id,
        segment=request.segment,
        capacity_kw=request.capacity_kw,
        pincode=request.pincode or lead.get("pincode"),
        latitude=lead.get("latitude"),
        longitude=lead.get("longitude"),
        exclude_partner_ids=request.exclude_partner_ids,
    )

    lead["status"] = "assigned" if result["routed"] else "awaiting_partner"
    lead["partner_id"] = result.get("partner_id")
    store.upsert_lead(lead)
    return result


@whatsapp_router.get("/partners/scorecard")
async def scorecard(window_days: int = 30):
    return {"window_days": window_days,
            "partners": tracking_engine.partner_scorecard(window_days)}


# --------------------------- analytics -------------------------------

@whatsapp_router.get("/analytics/leakage")
async def leakage(stale_hours: float = 48.0):
    return tracking_engine.detect_leakage(stale_hours=stale_hours)


@whatsapp_router.get("/analytics/funnel")
async def funnel(window_days: int = 90):
    return tracking_engine.funnel_metrics(window_days)


@whatsapp_router.post("/analytics/retrain")
async def retrain(min_samples: int = 30):
    """
    Closed loop: pull terminal outcomes out of the event log and refit the
    policy. Returns the prior when there is not enough history, which is
    the honest answer on day one.
    """
    rows = tracking_engine.training_rows()
    return PolicyLearner().learn(
        rows=rows, target="funded", min_samples=min_samples
    )


@whatsapp_router.get("/analytics/events")
async def events(lead_id: str | None = None, event_type: str | None = None,
                 limit: int = 200):
    return {"events": store.list_events(lead_id, event_type, limit)}


# ---- merged from backend/app/routers/insights.py ----
"""
Heatmap, closed-loop learning, and the partner-facing view.

Partner endpoints are deliberately scoped: a partner sees only their own
assigned leads, and only the fields they need to make the call. Scores and
internal reasoning stay on the platform side.
"""



























insights_router = APIRouter(prefix="/api/v1", tags=["insights"])

_solar_resource = SolarResourceProvider()

GEO_SUFFIXES = {".geojson", ".json", ".shp", ".gpkg", ".parquet", ".fgb"}


def _require_readable(source: str, field: str) -> None:
    """
    Fail fast with an actionable message. A missing file should never
    surface as a 500 -- the caller can fix a path, not a stack trace.
    """
    if "://" in source:
        return                      # remote URI, let the driver try

    path = Path(source).expanduser()
    if not path.exists():
        raise HTTPException(
            status_code=400,
            detail=(
                f"{field} not found: '{source}' (resolved to "
                f"'{path.resolve()}'). Generate demo data with "
                f"'python scripts/make_demo_data.py', or pass an absolute "
                f"path -- relative paths resolve against the server's "
                f"working directory, not yours."
            ),
        )
    if path.is_dir():
        raise HTTPException(
            status_code=400,
            detail=f"{field} is a directory, not a file: '{source}'",
        )
    if path.suffix.lower() not in GEO_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"{field} has an unexpected extension '{path.suffix}'. "
                f"Expected one of {sorted(GEO_SUFFIXES)}."
            ),
        )


# ----------------------------- heatmap -------------------------------

@insights_router.post("/heatmap/cluster")
async def cluster_heatmap(request: HeatmapRequest):
    """
    Total addressable kW across a cluster, as GeoJSON.

    mode=grid       equal-area cells, always available
    mode=cadastral  aggregated to real plot boundaries with their
                    attributes (requires cadastral_source)
    mode=both       returns both layers in one response

    run_solar=true applies shading-adjusted capacity instead of the raw
    geometric roof estimate. Slower, and worth it for a final territory
    plan rather than an exploratory sweep.
    """
    _require_readable(request.building_source, "building_source")
    if request.cadastral_source:
        _require_readable(request.cadastral_source, "cadastral_source")

    try:
        buildings, metric_crs = load_candidates(
            request.building_source,
            request.latitude,
            request.longitude,
            request.radius_m,
            request.max_buildings,
        )
    except Exception as exc:
        # pyogrio raises DataSourceError, which subclasses RuntimeError --
        # not OSError -- so a narrow except turns a bad path into an
        # opaque 500. Catch broadly and return the real reason.
        raise HTTPException(
            status_code=400,
            detail=(
                f"could not read building_source "
                f"'{request.building_source}': {type(exc).__name__}: {exc}"
            ),
        )

    if buildings.empty:
        raise HTTPException(status_code=404,
                            detail="no buildings within the requested radius")

    solar_results = None
    if request.run_solar:
        resource = _solar_resource.get(
            request.latitude, request.longitude, request.data_mode
        )
        solar_results, _ = analyze_solar(
            buildings, request.latitude, request.longitude,
            resource, request.detail_top_n,
        )

    response: dict = {
        "query": {
            "latitude": request.latitude,
            "longitude": request.longitude,
            "radius_m": request.radius_m,
            "metric_crs": metric_crs,
            "building_count": int(len(buildings)),
            "capacity_basis": (
                "shading_adjusted" if request.run_solar
                else "geometric_roof_estimate"
            ),
        }
    }

    if request.mode in {"grid", "both"}:
        response["grid"] = heatmap_engine.grid_heatmap(
            buildings, request.latitude, request.longitude,
            solar_results=solar_results,
            cell_size_m=request.cell_size_m,
            min_buildings_per_cell=request.min_buildings_per_cell,
        )

    if request.mode in {"cadastral", "both"}:
        if not request.cadastral_source:
            raise HTTPException(
                status_code=400,
                detail="cadastral_source is required for cadastral mode",
            )
        try:
            response["cadastral"] = heatmap_engine.cadastral_heatmap(
                buildings, request.latitude, request.longitude,
                cadastral_source=request.cadastral_source,
                solar_results=solar_results,
                min_kw=request.min_kw,
            )
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"could not build cadastral layer from "
                    f"'{request.cadastral_source}': "
                    f"{type(exc).__name__}: {exc}"
                ),
            )

    return response


@insights_router.get("/heatmap/leads")
async def lead_heatmap(
    min_lon: float | None = Query(None), min_lat: float | None = Query(None),
    max_lon: float | None = Query(None), max_lat: float | None = Query(None),
    min_propensity: float = 0, limit: int = 2000,
):
    """
    Scored leads inside a map viewport, as GeoJSON points. This is the
    layer the dashboard map draws on top of the capacity surface.

    The four bbox parameters are optional. Omitting any of them falls back
    to the target-area box around EPIP-Sitapura, so "give me everything" is
    expressible without repeating the coordinates the map already knows.
    """
    if None in (min_lon, min_lat, max_lon, max_lat):
        area_lat = TARGET_AREA["latitude"]
        area_lon = TARGET_AREA["longitude"]
        radius_m = TARGET_AREA["radius_m"]
        d_lat = radius_m / 111_320.0
        d_lon = radius_m / (
            111_320.0 * math.cos(math.radians(area_lat))
        )
        min_lon = area_lon - d_lon if min_lon is None else min_lon
        max_lon = area_lon + d_lon if max_lon is None else max_lon
        min_lat = area_lat - d_lat if min_lat is None else min_lat
        max_lat = area_lat + d_lat if max_lat is None else max_lat

    leads = store.list_leads(
        min_propensity=min_propensity,
        bbox=(min_lon, min_lat, max_lon, max_lat),
        limit=limit,
    )

    features = [
        {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [lead["longitude"], lead["latitude"]],
            },
            "properties": {
                "lead_id": lead.get("lead_id"),
                "propensity_score": lead.get("propensity_score"),
                "financing_score": lead.get("financing_score"),
                "solar_score": lead.get("solar_score"),
                "routing_class": lead.get("routing_class"),
                "capacity_kw": lead.get("capacity_kw")
                or lead.get("pv_capacity_kw"),
                "segment": lead.get("segment"),
                "status": lead.get("status"),
            },
        }
        for lead in leads
        if lead.get("latitude") is not None
        and lead.get("longitude") is not None
    ]

    return {
        "type": "FeatureCollection",
        "features": features,
        "summary": {
            "returned": len(features),
            "leads_without_coordinates": len(leads) - len(features),
        },
    }


# ----------------------------- learning ------------------------------

@insights_router.post("/learning/run")
async def run_learning(min_samples: int = 30):
    """
    Full closed-loop cycle: collect terminal outcomes, name the mistakes,
    check calibration, refit, and persist a new model version.
    """
    return learning_engine.learn(min_samples=min_samples)


@insights_router.get("/learning/mistakes")
async def mistakes(
    propensity_bar: float = 55.0, financing_bar: float = 50.0
):
    """
    Where the score was wrong, split by error class.

    False positives cost field visits. False negatives cost revenue and
    are invisible unless sub-threshold leads are tracked, which they are.
    """
    outcomes = learning_engine.collect_outcomes()
    return learning_engine.analyse_mistakes(
        outcomes, propensity_bar, financing_bar
    )


@insights_router.get("/learning/calibration")
async def calibration(bins: int = 5):
    outcomes = learning_engine.collect_outcomes()
    return {
        "sample_count": len(outcomes),
        "bands": learning_engine.calibrate(outcomes, bins),
    }


@insights_router.get("/learning/model")
async def current_model():
    model = learning_engine.current_model()
    if not model:
        raise HTTPException(status_code=404,
                            detail="no model trained yet")
    return model


@insights_router.post("/learning/apply")
async def apply_adjustment(request: ScoreAdjustmentRequest):
    return learning_engine.apply_learned_adjustment(
        request.propensity_score, request.financing_score
    )


# ------------------------- partner-facing view -----------------------

@insights_router.get("/partner-portal/{partner_id}/leads")
async def partner_leads(
    partner_id: str,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
):
    """
    A partner's own queue. Internal scores are withheld deliberately --
    a partner who can see the propensity score will work the top of the
    list and let the rest rot, which is the leakage the PS asks us to
    prevent. They get the SLA clock instead.
    """
    registry = partner_engine.get_registry()
    known = {p.partner_id for p in registry.partners}
    if partner_id not in known:
        raise HTTPException(status_code=404, detail="unknown partner")

    leads = store.list_leads(
        partner_id=partner_id, status=status,
        limit=limit, offset=offset,
    )
    total = store.count_leads(partner_id=partner_id, status=status)

    events = store.list_events(limit=5000)
    assigned_at = {}
    for event in sorted(events, key=lambda e: e["created_at"]):
        if event["event_type"] == "assigned" and event["lead_id"]:
            assigned_at[event["lead_id"]] = event["created_at"]

    items = []
    for lead in leads:
        offer = (lead.get("offer") or {}).get("capex_option", {})
        items.append({
            "lead_id": lead.get("lead_id"),
            "status": lead.get("status"),
            "segment": lead.get("segment"),
            "pincode": lead.get("pincode"),
            "latitude": lead.get("latitude"),
            "longitude": lead.get("longitude"),
            "recommended_capacity_kw": (
                lead.get("capacity_kw") or lead.get("pv_capacity_kw")
            ),
            "estimated_monthly_savings_rs": offer.get("monthly_savings_rs"),
            "indicative_emi_rs": offer.get("monthly_emi_rs"),
            "roof_photo_url": (
                lead.get("qualification", {}).get("roof_photo_url")
            ),
            "owned_roof": lead.get("qualification", {}).get("owned_roof"),
            "sanctioned_load_kw": (
                lead.get("qualification", {}).get("sanctioned_load_kw")
            ),
            "assigned_at": assigned_at.get(lead.get("lead_id")),
            "language": lead.get("language"),
        })

    return {
        "partner_id": partner_id,
        "total": total,
        "limit": limit,
        "offset": offset,
        "leads": items,
    }


@insights_router.get("/partner-portal/{partner_id}/summary")
async def partner_summary(partner_id: str, window_days: int = 30):
    cards = tracking_engine.partner_scorecard(window_days)
    mine = next(
        (c for c in cards if c["partner_id"] == partner_id), None
    )

    leakage = tracking_engine.detect_leakage()
    overdue = [
        record for record in leakage["untouched"]
        if record["partner_id"] == partner_id
    ]

    return {
        "partner_id": partner_id,
        "window_days": window_days,
        "scorecard": mine or {
            "partner_id": partner_id, "assigned": 0,
            "note": "no activity in window",
        },
        "overdue_contacts": overdue,
        "open_leads": store.count_leads(
            partner_id=partner_id, status="assigned"
        ),
    }


@insights_router.post("/partner-portal/{partner_id}/leads/{lead_id}/status")
async def partner_update_status(
    partner_id: str, lead_id: str, status: str,
    note: str | None = None,
):
    """
    Partner-side status transition. Routed through the tracking engine so
    the SLA clock and leakage detection stay consistent with platform-side
    updates.
    """
    lead = store.get_lead(lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="lead not found")
    if lead.get("partner_id") != partner_id:
        raise HTTPException(status_code=403,
                            detail="lead is not assigned to this partner")

    allowed = {"contacted", "qualified", "submitted",
               "funded", "dropped", "rejected"}
    if status not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"status must be one of {sorted(allowed)}",
        )

    result = tracking_engine.evaluate_event({
        "lead_id": lead_id,
        "status": status,
        "timestamp": store.now_iso(),
        "partner_id": partner_id,
        "contract_sla_hours": 24,
    })

    if note:
        store.record_event("partner_note", lead_id=lead_id,
                           partner_id=partner_id, payload={"note": note})
    return result


@insights_router.post("/partner-portal/{partner_id}/leads/{lead_id}/reject")
async def partner_reject(partner_id: str, lead_id: str, reason: str):
    """
    Hand a lead back. It is immediately re-routed to the next best partner
    excluding this one, so a rejection does not silently park a qualified
    lead forever.
    """
    lead = store.get_lead(lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="lead not found")

    store.record_event("partner_rejected", lead_id=lead_id,
                       partner_id=partner_id, payload={"reason": reason})

    rerouted = partner_engine.route_lead(
        lead_id=lead_id,
        segment=lead.get("segment", "residential"),
        capacity_kw=lead.get("capacity_kw") or 0,
        pincode=lead.get("pincode"),
        latitude=lead.get("latitude"),
        longitude=lead.get("longitude"),
        exclude_partner_ids=[partner_id],
    )

    lead["partner_id"] = rerouted.get("partner_id")
    lead["status"] = "assigned" if rerouted["routed"] else "awaiting_partner"
    store.upsert_lead(lead)

    return {"released_from": partner_id, "rerouted": rerouted}


# --------------------- module 1-2 ingestion --------------------------

@insights_router.post("/ingest/candidates")
async def ingest_candidates(request: CandidateIngestRequest):
    """
    Accept module 1-2's candidate rooftop/SME list and run every record
    through viability, financing, scoring and (optionally) routing.

    Records that cannot be located are reported in `skipped_detail` with a
    reason rather than dropped silently, so a broken column mapping is
    visible on the first run instead of showing up as a short lead count.
    """
    records = request.records[:request.max_records]

    result = get_ingestor().ingest(
        records=records,
        sla=request.sla,
        data_mode=request.data_mode,
        auto_route=request.auto_route,
    )

    if not request.include_leads:
        result.pop("leads", None)
    return result


@insights_router.get("/ingest/schema")
async def ingest_schema():
    """
    The field aliases ingestion understands. Hand this to whoever owns
    modules 1-2 -- matching any one alias per row is enough.
    """
    return {
        "accepted_aliases": ALIASES,
        "required": [
            "one of latitude+longitude, or a resolvable pincode",
            "one of roof_area_m2 aliases (else capacity falls back to "
            "consumption and sanctioned load only)",
        ],
        "segment_values": sorted(set(SEGMENT_MAP.values())),
        "segment_aliases": SEGMENT_MAP,
        "industrial_poi_categories": sorted(INDUSTRIAL_POI),
        "module_1_2_contract": {
            "file": "outputs/target_universe.csv",
            "verified_columns": [
                "building_id", "latitude", "longitude", "building_area_m2",
                "segment", "place_category", "place_name", "place_address",
                "candidate_pincode", "industrial_cluster",
                "industrial_cluster_match", "udyam_available",
                "mca_available", "gst_available", "candidate_rank",
                "candidate_priority",
            ],
            "not_supplied_by_module_1_2": [
                "sanctioned_load_kw", "monthly_consumption_kwh",
                "business_vintage_years",
            ],
            "note": (
                "Missing fields are assumed conservatively at ingest and "
                "replaced with real values during WhatsApp qualification."
            ),
        },
        "example": {
            "building_uid": "OSM-way-12345",
            "lat": 26.9124, "lon": 75.7873,
            "roof_area_m2": 850,
            "pincode": "302015",
            "building_class": "factory",
            "sanctioned_load_kw": 120,
            "udyam": "UDYAM-RJ-17-0001234",
            "vintage_years": 6,
            "has_gst": True,
        },
    }


@insights_router.post("/ingest/file")
async def ingest_file(request: CandidateFileIngestRequest):
    """
    Ingest module 1-2's target_universe.csv directly.

    Defaults to include_leads=false because a full Jaipur universe is tens
    of thousands of rows -- fetch the results from /api/v1/leads instead of
    returning them all inline.
    """
    try:
        records = load_target_universe(request.path, request.limit)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"could not read '{request.path}': "
                   f"{type(exc).__name__}: {exc}",
        )

    if not records:
        raise HTTPException(status_code=400, detail="file contained no rows")

    result = get_ingestor().ingest(
        records=records,
        sla=request.sla,
        data_mode=request.data_mode,
        auto_route=request.auto_route,
    )
    result["source_file"] = request.path
    result["rows_read"] = len(records)

    if not request.include_leads:
        result.pop("leads", None)
    return result


# ---- merged from backend/app/main.py ----
@asynccontextmanager
async def lifespan(_app: FastAPI):

    store.init_db()

    # Give the WhatsApp flow real per-pincode irradiance, the correct
    # DISCOM tariff, and coordinates -- without this it uses a national
    # fallback and conversational leads never appear on the map.
    from flow import funnel as whatsapp_flow
    from flow.ingest import build_estimator

    whatsapp_flow.set_estimator(build_estimator())

    yield


app = FastAPI(
    lifespan=lifespan,
    title="Solar Lead Discovery and Qualification API",
    version="1.0.0",
    description="Backend-only GeoAI solar lead intelligence platform"
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


lead_engine = LeadEngine()
policy_learner = PolicyLearner()


app.include_router(
    whatsapp_router
)

app.include_router(
    insights_router
)


@app.get(
    "/health"
)
async def health():

    return {
        "status": "ok",
        "service":
            "solar-lead-backend",
        "frontend":
            FRONTEND_DIST.is_dir(),
        "api_version":
            "v1"
    }


@app.get(
    "/api/v1/system/status"
)
async def system_status():

    return {
        "status": "operational",
        "engines": {
            "building":
                "ready",

            "solar":
                "ready",

            "economics":
                "ready",

            "financing":
                "ready",

            "scoring":
                "ready",

            "policy_learning":
                "ready",

            "tracking":
                "ready"
        },

        "integrations": {
            "frontend":
                "api_ready",

            "whatsapp":
                "webhook_ready",

            "partner_routing":
                "api_ready"
        }
    }


@app.post(
    "/api/v1/analyze"
)
async def analyze(
    request: AnalysisRequest
):

    result = lead_engine.analyze(
        request
    )

    for lead in result["leads"]:

        record = dict(lead)

        record["lead_id"] = (
            lead["building_uid"]
        )

        record["status"] = "new"

        record["source"] = (
            "outbound_discovery"
        )

        record["pincode"] = (
            request.customer.model_dump()
            .get("pincode")
        )

        record["segment"] = (
            request.customer.segment
        )

        store.upsert_lead(record)

        store.record_event(
            "new",
            lead_id=record["lead_id"],
            payload={
                "propensity_score":
                    record["propensity_score"],

                "financing_score":
                    record["financing_score"]
            }
        )

    return result


@app.post(
    "/api/v1/solar/analyze"
)
async def solar_analyze(
    request: SolarAnalysisRequest
):

    buildings, _ = load_candidates(
        request.building_source,
        request.latitude,
        request.longitude,
        request.radius_m,
        request.max_buildings
    )

    resource = (
        lead_engine
        .solar_resource
        .get(
            request.latitude,
            request.longitude,
            request.data_mode
        )
    )

    results, optimum = analyze_solar(
        buildings,
        request.latitude,
        request.longitude,
        resource,
        request.detail_top_n
    )

    return {
        "solar_resource":
            resource,

        "optimum":
            optimum,

        "candidate_count":
            len(results),

        "buildings":
            results.to_dict(
                orient="records"
            )
    }


@app.post(
    "/api/v1/financing/evaluate"
)
async def financing_evaluate(
    request: FinancingRequest
):

    score, reasons = (
        calculate_financing_score(
            gst_registered=(
                request.gst_registered
            ),
            business_vintage_years=(
                request.business_vintage_years
            ),
            credit_score=(
                request.credit_score
            )
        )
    )

    return {
        "financing_score":
            score,

        "eligible":
            score
            >= request.sla
            .minimum_financing_score,

        "reasons":
            reasons
    }


@app.post(
    "/api/v1/scoring/evaluate"
)
async def scoring_evaluate(
    request: LeadScoreRequest
):

    solar_score = request.solar_score

    propensity = (
        calculate_propensity_score(
            solar_score=solar_score,
            payback_years=request.payback_years,
            irr_pct=request.irr_pct,
            tariff_rs_kwh=request.tariff_rs_kwh,
            outage_hours=request.outage_hours,
            owned_roof=request.owned_roof,
            bill_count=request.bill_count,
            roof_photo_uploaded=(
                request.roof_photo_uploaded
            ),
            sla=request.sla
        )
    )

    routing = (
        determine_routing_class(
            propensity,
            request.financing_score
        )
    )

    sla_result = (
        evaluate_sla(
            propensity,
            request.financing_score,
            solar_score,
            request.payback_years,
            request.sla
        )
    )

    return {
        "solar_score":
            solar_score,

        "propensity_score":
            propensity,

        "financing_score":
            request.financing_score,

        "routing_class":
            routing,

        "sla":
            sla_result
    }


@app.post(
    "/api/v1/policy/learn"
)
async def learn_policy(
    request: PolicyLearnRequest
):

    return policy_learner.learn(
        rows=request.rows,
        target=request.target,
        min_samples=request.min_samples
    )


@app.get(
    "/api/v1/leads"
)
async def get_leads(
    minimum_propensity_score: float = 0,
    minimum_financing_score: float = 0,
    routing_class: str | None = None,
    status: str | None = None,
    partner_id: str | None = None,
    limit: int = 100,
    offset: int = 0
):

    leads = store.list_leads(
        min_propensity=(
            minimum_propensity_score
        ),
        min_financing=(
            minimum_financing_score
        ),
        routing_class=routing_class,
        status=status,
        partner_id=partner_id,
        limit=limit,
        offset=offset
    )

    total = store.count_leads(
        min_propensity=(
            minimum_propensity_score
        ),
        min_financing=(
            minimum_financing_score
        ),
        routing_class=routing_class,
        status=status,
        partner_id=partner_id
    )

    return {
        "count":
            len(leads),

        "total":
            total,

        "limit":
            limit,

        "offset":
            offset,

        "has_more":
            offset + len(leads) < total,

        "leads":
            leads
    }


@app.get(
    "/api/v1/leads/{lead_id}"
)
async def get_lead(
    lead_id: str
):

    lead = store.get_lead(
        lead_id
    )

    if lead is None:

        raise HTTPException(
            status_code=404,
            detail="Lead not found"
        )

    return lead


@app.patch(
    "/api/v1/leads/{lead_id}/qualification"
)
async def update_qualification(
    lead_id: str,
    request: QualificationUpdate
):

    lead = store.get_lead(
        lead_id
    )

    if lead is None:

        raise HTTPException(
            status_code=404,
            detail="Lead not found"
        )

    update = request.model_dump(
        exclude_none=True
    )

    qualification = lead.setdefault(
        "qualification",
        {}
    )

    qualification.update(
        update
    )

    if update.get("customer_phone"):

        lead["phone"] = update[
            "customer_phone"
        ]

    store.upsert_lead(lead)

    return {
        "lead_id":
            lead_id,

        "qualification":
            qualification,

        "status":
            "updated"
    }


@app.post(
    "/api/v1/tracking/evaluate"
)
async def tracking_evaluate(
    event: LeadEvent
):

    return evaluate_event(
        event
    )


@app.post(
    "/api/v1/frontend/analyze"
)
async def frontend_analyze(
    request: AnalysisRequest
):

    return await analyze(
        request
    )


@app.get(
    "/api/v1/frontend/leads"
)
async def frontend_leads(
    minimum_propensity_score: float = 0,
    minimum_financing_score: float = 0,
    routing_class: str | None = None,
    limit: int = 100
):

    return await get_leads(
        minimum_propensity_score=minimum_propensity_score,
        minimum_financing_score=minimum_financing_score,
        routing_class=routing_class,
        limit=limit,
    )


@app.get(
    "/api/v1/frontend/leads/{lead_id}"
)
async def frontend_lead(
    lead_id: str
):

    return await get_lead(
        lead_id
    )


# BRIEF 0009. Mount the built site LAST so every /api and /health route above
# wins the match. hash routing means the app needs no server-side fallback.
if FRONTEND_DIST.is_dir():
    app.mount(
        "/",
        StaticFiles(directory=str(FRONTEND_DIST), html=True),
        name="frontend",
    )
