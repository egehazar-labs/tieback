from dataclasses import replace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from evals.run_sites import FOLDER, documents
from tieback.sites.model import Market, Site, delay, evaluate, flips, highest_bridge_price, rank, shock

SITE = Site(
    "A",
    grid_months=19,
    grid_cost=21,
    capex_per_mw=11.2,
    land_cost=7,
    fibre_cost=2.4,
    power_usd_mwh=62,
    rent_usd_kw_month=167,
    longstop_months=24,
)
OTHER = Site(
    "B",
    grid_months=32,
    grid_cost=9,
    capex_per_mw=11.0,
    land_cost=4,
    fibre_cost=8.5,
    power_usd_mwh=58,
    rent_usd_kw_month=159,
    longstop_months=40,
)
MARKET = Market()


def test_present_value_matches_a_direct_sum():
    r = evaluate(SITE, MARKET)
    assert r.npv == pytest.approx(sum(f / 1.10 ** (m / 12) for m, f in enumerate(r.flows)))
    assert -sum(f for f in r.flows[:20] if f < 0) == pytest.approx(r.capex)


@settings(max_examples=60, deadline=None)
@given(st.floats(0, 24), st.floats(0.1, 12))
def test_a_longer_slip_never_helps(slip, more):
    assert evaluate(delay(SITE, slip + more), MARKET).npv <= evaluate(delay(SITE, slip), MARKET).npv + 1e-9


@settings(max_examples=60, deadline=None)
@given(
    st.sampled_from(["capex_per_mw", "land_cost", "grid_cost", "fibre_cost", "power_usd_mwh"]),
    st.floats(1.01, 1.5),
)
def test_higher_costs_never_help(field, factor):
    worse = replace(SITE, **{field: getattr(SITE, field) * factor})
    assert evaluate(worse, MARKET).npv < evaluate(SITE, MARKET).npv


def test_the_tenant_leaves_only_after_the_deadline():
    assert evaluate(delay(SITE, 5), MARKET).anchor_kept
    assert not evaluate(delay(SITE, 5.1), MARKET).anchor_kept


def test_a_flip_is_exactly_where_the_ranking_changes():
    found = {f.assumption: f for f in flips([SITE, OTHER], MARKET, {"slip_months": 9})}
    at = found["slip_months"].flips_at
    assert found["slip_months"].critical
    assert rank([delay(SITE, at - 0.01), OTHER], MARKET)[0][0].name == "A"
    assert rank([delay(SITE, at + 0.01), OTHER], MARKET)[0][0].name == "B"


def test_the_bridge_price_is_the_point_of_indifference():
    late = delay(SITE, 6)
    price = highest_bridge_price(late, MARKET)
    assert evaluate(late, replace(MARKET, bridge_usd_mwh=price), bridge=True).npv == pytest.approx(
        evaluate(late, MARKET).npv, abs=1e-6
    )


def test_a_rate_shock_lowers_every_site():
    for s in (SITE, OTHER):
        assert evaluate(s, shock(MARKET, 100)).npv < evaluate(s, MARKET).npv


def test_every_site_has_a_complete_file():
    for folder in FOLDER.iterdir():
        if folder.is_dir():
            assert len(documents(folder.name)) == 4
