// The site model, ported line by line from src/tieback/sites/model.py so the sliders run in the browser.
// tests/test_web_model.py checks that both give the same values to nine decimals.
const HOURS = 730.5;

export const MARKET = {
  discount_rate: 0.1, horizon_months: 240, exit_multiple: 14,
  bridge_capex_per_mw: 0.55, bridge_usd_mwh: 165,
};

export function evaluate(site, market = MARKET, bridge = false) {
  const building = site.it_mw * site.capex_per_mw;
  const capex = building + site.land_cost + site.fibre_cost + site.grid_cost;
  const planned = Math.max(site.build_months, site.grid_months);
  const energised = planned + site.slip_months;
  const start = bridge ? planned : energised;
  const kept = start <= site.longstop_months;
  const ramp = kept ? site.ramp_months : site.fallback_ramp_months;
  const rent = (site.it_mw * 1000 * site.occupancy * site.rent_usd_kw_month) / 1e6;
  const overhead = (site.it_mw * site.occupancy * (site.pue - 1) * HOURS * site.power_usd_mwh) / 1e6;
  const cost = overhead + (site.opex_share * site.it_mw * site.capex_per_mw) / 12;
  const monthly = (1 + market.discount_rate) ** (1 / 12) - 1;
  const flows = [-site.land_cost];
  for (let month = 1; month <= market.horizon_months; month++) {
    let flow = 0;
    if (planned - site.build_months < month && month <= planned) flow -= (building + site.fibre_cost) / site.build_months;
    if (month <= planned) flow -= site.grid_cost / planned;
    const since = month - start;
    if (since <= 0) {
      if (month > planned) flow -= site.standing_cost;
    } else {
      const share = Math.min(Math.max((since - 0.5) / ramp, 0), 1) * Math.min(since, 1);
      flow += rent * share - cost * Math.min(since, 1);
      if (bridge && month <= energised) flow -= (site.it_mw * site.occupancy * share * site.pue * HOURS * market.bridge_usd_mwh) / 1e6;
    }
    flows.push(flow);
  }
  if (bridge && site.slip_months > 0) flows[Math.round(planned)] -= market.bridge_capex_per_mw * site.it_mw;
  const yearly = (rent - cost) * 12;
  flows[flows.length - 1] += market.exit_multiple * yearly;
  const npv = flows.reduce((sum, f, m) => sum + f / (1 + monthly) ** m, 0);
  return { npv, start_month: start, anchor_kept: kept, capex, yearly_noi: yearly };
}

export const slip = (site, months) => ({ ...site, slip_months: site.slip_months + months });
export const shock = (market, bp) => ({ ...market, discount_rate: market.discount_rate + bp / 1e4 });
export const rank = (sites, market = MARKET) =>
  sites.map((s) => ({ site: s, ...evaluate(s, market) })).sort((a, b) => b.npv - a.npv);
