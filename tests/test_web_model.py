"""The browser and the service must never disagree about a value."""

import json
import shutil
import subprocess
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from tieback.sites.model import Market, Site, evaluate, shock

WEB = Path(__file__).resolve().parents[1] / "web"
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


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_browser_model_matches_python():
    cases = []
    for grid in (12, 19, 32):
        for slip in (0, 2.5, 6, 11):
            for bp in (-100, 0, 250):
                for bridge in (False, True):
                    cases.append(
                        (replace(SITE, grid_months=grid, slip_months=slip), shock(Market(), bp), bridge)
                    )
    script = f"""
      import {{ evaluate, MARKET }} from {json.dumps((WEB / "model.js").as_uri())};
      const cases = JSON.parse(await new Promise(r => {{ let s = ""; process.stdin.on("data", d => s += d).on("end", () => r(s)); }}));
      console.log(JSON.stringify({{ market: MARKET, values: cases.map(([s, m, b]) => evaluate(s, m, b).npv) }}));
    """
    body = json.dumps([[asdict(s), asdict(m), b] for s, m, b in cases])
    out = json.loads(
        subprocess.run(
            ["node", "--input-type=module", "-e", script],
            input=body,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    assert out["market"] == asdict(Market())
    for (s, m, b), value in zip(cases, out["values"], strict=True):
        assert value == pytest.approx(evaluate(s, m, bridge=b).npv, abs=1e-9)
