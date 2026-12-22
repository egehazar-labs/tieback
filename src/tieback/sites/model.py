"""Monthly cash-flow model for a colocation data center, from the investment decision to a fixed horizon.

The horizon is fixed on purpose. A late grid connection then costs real operating months, as it does for an investor
with a fund life or a lease end date, instead of only pushing the same cash flows to the right.

A date that is late but known differs from a date that slips. The build is timed to finish on the planned grid date, so
a long plan defers the spending. A slip comes after the money is spent.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, replace

HOURS = 730.5


@dataclass(frozen=True)
class Site:
    """Inputs for one site. Money is in millions of US dollars unless the name says otherwise."""

    name: str
    grid_months: float  # from decision to the planned energisation date
    grid_cost: float
    capex_per_mw: float
    land_cost: float
    fibre_cost: float
    power_usd_mwh: float
    rent_usd_kw_month: float
    longstop_months: float  # the anchor tenant may walk away if service starts later than this
    slip_months: float = 0  # unplanned delay after the build is committed
    build_months: float = 18
    it_mw: float = 24
    pue: float = 1.3
    ramp_months: float = 12  # lease-up with the anchor tenant
    fallback_ramp_months: float = 30  # lease-up if the anchor tenant has walked away
    occupancy: float = 0.95
    opex_share: float = 0.022  # yearly operating cost as a share of capex
    standing_cost: float = 0.35  # per month, for a finished building without power


@dataclass(frozen=True)
class Market:
    discount_rate: float = 0.10
    horizon_months: int = 240
    exit_multiple: float = 14.0  # of the last year's net operating income
    bridge_capex_per_mw: float = 0.55  # rented on-site generation: mobilisation
    bridge_usd_mwh: float = 165.0  # its energy cost above grid power


@dataclass(frozen=True)
class Result:
    npv: float
    start_month: float
    anchor_kept: bool
    capex: float
    yearly_noi: float
    flows: tuple[float, ...]


def _steady(site: Site) -> tuple[float, float]:
    """Monthly rent and monthly landlord cost at full occupancy."""
    rent = site.it_mw * 1000 * site.occupancy * site.rent_usd_kw_month / 1e6
    # Tenants pay for their own load. The landlord carries the overhead between PUE and 1.
    overhead = site.it_mw * site.occupancy * (site.pue - 1) * HOURS * site.power_usd_mwh / 1e6
    return rent, overhead + site.opex_share * site.it_mw * site.capex_per_mw / 12


def evaluate(site: Site, market: Market, *, bridge: bool = False) -> Result:
    """Net present value. With `bridge`, rented generators carry the site through a slip in the grid date."""
    building = site.it_mw * site.capex_per_mw
    capex = building + site.land_cost + site.fibre_cost + site.grid_cost
    planned = max(site.build_months, site.grid_months)
    energised = planned + site.slip_months
    start = planned if bridge else energised
    kept = start <= site.longstop_months
    ramp = site.ramp_months if kept else site.fallback_ramp_months
    rent, cost = _steady(site)
    monthly = (1 + market.discount_rate) ** (1 / 12) - 1

    flows = [-site.land_cost]
    for month in range(1, market.horizon_months + 1):
        flow = 0.0
        if planned - site.build_months < month <= planned:
            flow -= (building + site.fibre_cost) / site.build_months
        if month <= planned:
            flow -= site.grid_cost / planned
        since = month - start
        if since <= 0:
            if month > planned:
                flow -= site.standing_cost
        else:
            # Fractional first month and linear lease-up, so the value moves smoothly with the dates.
            share = min(max((since - 0.5) / ramp, 0.0), 1.0) * min(since, 1.0)
            flow += rent * share - cost * min(since, 1.0)
            if bridge and month <= energised:
                flow -= site.it_mw * site.occupancy * share * site.pue * HOURS * market.bridge_usd_mwh / 1e6
        flows.append(flow)
    if bridge and site.slip_months > 0:
        flows[round(planned)] -= market.bridge_capex_per_mw * site.it_mw
    yearly = (rent - cost) * 12
    flows[-1] += market.exit_multiple * yearly
    npv = sum(f / (1 + monthly) ** m for m, f in enumerate(flows))
    return Result(npv, start, kept, capex, yearly, tuple(flows))


def delay(site: Site, months: float) -> Site:
    return replace(site, slip_months=site.slip_months + months)


def shock(market: Market, basis_points: float) -> Market:
    return replace(market, discount_rate=market.discount_rate + basis_points / 1e4)


def rank(sites: list[Site], market: Market) -> list[tuple[Site, Result]]:
    return sorted(((s, evaluate(s, market)) for s in sites), key=lambda x: -x[1].npv)


# Whether a higher value of the assumption helps the site.
ASSUMPTIONS = {
    "slip_months": -1,
    "grid_cost": -1,
    "capex_per_mw": -1,
    "land_cost": -1,
    "fibre_cost": -1,
    "power_usd_mwh": -1,
    "rent_usd_kw_month": +1,
    "build_months": -1,
    "pue": -1,
    "occupancy": +1,
}
assert set(ASSUMPTIONS) <= {f.name for f in fields(Site)}


@dataclass(frozen=True)
class Flip:
    """How far one assumption about the leading site can move before another site takes first place."""

    assumption: str
    base: float
    flips_at: float | None  # None: not within the bounds searched
    limit: float  # the least favourable value the evidence allows
    new_leader: str | None

    @property
    def critical(self) -> bool:
        """The ranking changes inside the range that the evidence allows."""
        if self.flips_at is None:
            return False
        lo, hi = sorted((self.base, self.limit))
        return lo <= self.flips_at <= hi


def flips(sites: list[Site], market: Market, limits: dict[str, float], *, stretch: float = 0.6) -> list[Flip]:
    """For each assumption, search from its base value towards worse values and find where the ranking changes."""
    ranked = rank(sites, market)
    leader = ranked[0][0]
    rivals = {s.name: r.npv for s, r in ranked[1:]}
    best_name = max(rivals, key=rivals.get)
    best = rivals[best_name]
    out = []
    for name, sign in ASSUMPTIONS.items():
        base = getattr(leader, name)
        far = base * (1 - sign * stretch) if base else 24.0
        limit = limits.get(name, base)
        far = min(far, limit) if sign > 0 else max(far, limit)

        def behind(value: float, name: str = name) -> bool:
            return evaluate(replace(leader, **{name: value}), market).npv < best

        flip = None
        # Coarse scan first: the anchor tenant's deadline makes the value drop in a step.
        steps = [base + (far - base) * i / 120 for i in range(121)]
        for a, b in zip(steps, steps[1:], strict=False):
            if behind(b):
                for _ in range(50):
                    mid = (a + b) / 2
                    a, b = (a, mid) if behind(mid) else (mid, b)
                flip = b
                break
        out.append(Flip(name, base, flip, limit, best_name if flip is not None else None))
    return sorted(
        out,
        key=lambda f: (
            not f.critical,
            abs((f.flips_at - f.base) / (f.base or 24)) if f.flips_at is not None else 9,
        ),
    )


def winner_map(
    sites: list[Site], market: Market, delays: list[float], shocks: list[float]
) -> list[list[str]]:
    """Who leads if the leading site's grid date slips by each delay, under each rate shock (rows)."""
    leader = rank(sites, market)[0][0].name
    return [
        [
            rank([delay(s, d) if s.name == leader else s for s in sites], shock(market, bp))[0][0].name
            for d in delays
        ]
        for bp in shocks
    ]


def highest_bridge_price(site: Site, market: Market) -> float | None:
    """The most this site can pay per MWh of on-site generation before waiting for the grid is better."""
    if site.slip_months <= 0:
        return None
    wait = evaluate(site, market).npv
    lo, hi = 0.0, 2000.0
    if evaluate(site, replace(market, bridge_usd_mwh=lo), bridge=True).npv < wait:
        return 0.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (
            (mid, hi)
            if evaluate(site, replace(market, bridge_usd_mwh=mid), bridge=True).npv >= wait
            else (lo, mid)
        )
    return lo
