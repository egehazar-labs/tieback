"""One analysis of a set of sites: ranking, a grid slip, a rate shock, and the assumptions that decide it."""

from __future__ import annotations

from dataclasses import replace

from .extract import Input, limits
from .model import Market, Site, delay, evaluate, flips, highest_bridge_price, rank, shock

LABELS = {
    "slip_months": "slip in the grid date, months",
    "grid_cost": "grid connection cost, USD m",
    "capex_per_mw": "construction cost, USD m per MW",
    "land_cost": "land cost, USD m",
    "fibre_cost": "fibre cost, USD m",
    "power_usd_mwh": "energy price, USD per MWh",
    "rent_usd_kw_month": "rent, USD per kW per month",
    "build_months": "build time, months",
    "pue": "PUE",
    "occupancy": "occupancy",
}


def analyse(
    sites: list[Site],
    inputs: dict[str, dict[str, Input]],
    market: Market,
    *,
    slip: float = 6,
    basis_points: float = 100,
) -> dict:
    ranked = rank(sites, market)
    leader, base = ranked[0]
    late = delay(leader, slip)
    slipped = evaluate(late, market)
    kept = evaluate(replace(late, longstop_months=1e9), market)
    after = rank([late if s is leader else s for s in sites], market)
    after_shock = rank(sites, shock(market, basis_points))
    both = rank([late if s is leader else s for s in sites], shock(market, basis_points))
    bridge = highest_bridge_price(late, market)
    loss, late_revenue = round(base.npv - slipped.npv, 1), round(base.npv - kept.npv, 1)
    return {
        "leader": leader.name,
        "ranking": [
            {
                "site": s.name,
                "npv_usd_m": round(r.npv, 1),
                "service_starts_month": r.start_month,
                "capex_usd_m": round(r.capex, 1),
            }
            for s, r in ranked
        ],
        "grid_slip": {
            "months": slip,
            "npv_before_usd_m": round(base.npv, 1),
            "npv_after_usd_m": round(slipped.npv, 1),
            "loss_usd_m": loss,
            "loss_from_late_revenue_usd_m": late_revenue,
            "loss_from_losing_the_tenant_usd_m": round(loss - late_revenue, 1),  # so the printed parts add up
            "tenant_deadline_month": leader.longstop_months,
            "tenant_kept": slipped.anchor_kept,
            "new_leader": after[0][0].name,
            "npv_with_rented_generation_usd_m": round(evaluate(late, market, bridge=True).npv, 1),
            "highest_generation_premium_worth_paying_usd_mwh": None if bridge is None else round(bridge),
        },
        "rate_shock": {
            "basis_points": basis_points,
            "leader": after_shock[0][0].name,
            "npv_usd_m": round(after_shock[0][1].npv, 1),
            "leader_if_the_grid_also_slips": both[0][0].name,
        },
        "decisive_assumptions": [
            {
                "assumption": LABELS[f.assumption],
                "base": f.base,
                "ranking_changes_at": round(f.flips_at, 1),
                "file_allows": f.limit,
                "new_leader": f.new_leader,
            }
            for f in flips(sites, market, limits(inputs[leader.name], leader))
            if f.critical
        ],
        "evidence_conflicts": [
            {"site": n, "input": f, "value": i.value, "worst_in_file": i.worst, "passage": i.worst_passage}
            for n, fields in inputs.items()
            for f, i in fields.items()
            if i.worst is not None
        ],
    }
