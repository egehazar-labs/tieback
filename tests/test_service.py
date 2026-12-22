import psycopg
import psycopg.sql
import pytest
from fastapi.testclient import TestClient

from evals.run_bids import ROOT, load
from tieback.core import db


@pytest.fixture(scope="module")
def world(dsns, request):
    owner, app_dsn = dsns
    mp = pytest.MonkeyPatch()
    request.addfinalizer(mp.undo)
    mp.setenv("TIEBACK_DSN", app_dsn)
    mp.setenv("TIEBACK_LLM", "replay")
    mp.setenv("TIEBACK_CASSETTE", str(ROOT / "evals" / "cassettes" / "bids-dev-tool.jsonl"))
    from tieback.api.app import app

    users = {name: db.add_user(owner, name) for name in ("analyst", "approver", "outsider")}
    project = db.add_project(
        owner, "Generators", {users["analyst"][0]: "analyst", users["approver"][0]: "approver"}
    )
    other = db.add_project(owner, "Someone else's", {users["outsider"][0]: "approver"})
    client = TestClient(app)
    keys = {n: {"Authorization": f"Bearer {k}"} for n, (_, k) in users.items()}
    package = next(p for p in load("dev") if p["package"] == "gen")
    docs = [{"kind": "tender", "body": package["tender"]}]
    docs += [{"kind": "addendum", "position": i, "body": a} for i, a in enumerate(package["addenda"], 1)]
    docs += [{"kind": "quote", "supplier": q["supplier"], "body": q["text"]} for q in package["quotes"]]
    for d in docs:
        assert (
            client.post(f"/projects/{project}/documents", json=d, headers=keys["analyst"]).status_code == 201
        )
    checks = [
        client.post(
            f"/projects/{project}/bid-checks", json={"supplier": q["supplier"]}, headers=keys["analyst"]
        )
        for q in package["quotes"]
    ]
    assert all(c.status_code == 201 for c in checks), checks[0].text
    return {
        "client": client,
        "keys": keys,
        "project": project,
        "other": other,
        "package": package,
        "checks": [c.json() for c in checks],
        "owner": owner,
        "app": app_dsn,
        "users": users,
    }


def gaps(world, i=0):
    return (
        world["client"]
        .get(
            f"/bid-checks/{world['checks'][i]['id']}/findings?only_gaps=true",
            headers=world["keys"]["analyst"],
        )
        .json()
    )


def test_a_key_is_required(world):
    assert world["client"].get("/projects").status_code == 401
    assert world["client"].get("/projects", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_the_service_finds_every_planted_gap(world):
    for check, quote in zip(world["checks"], world["package"]["quotes"], strict=True):
        planted = {n for n, c in quote["clauses"].items() if c["gap"]}
        assert planted <= set(check["gaps"])


def test_another_project_does_not_exist_for_an_outsider(world):
    c, h = world["client"], world["keys"]["outsider"]
    assert [p["name"] for p in c.get("/projects", headers=h).json()] == ["Someone else's"]
    for path in ("comparison", "usage", "audit"):
        assert c.get(f"/projects/{world['project']}/{path}", headers=h).status_code == 404
    assert c.get(f"/bid-checks/{world['checks'][0]['id']}/findings", headers=h).status_code == 404
    assert (
        c.post(
            f"/findings/{gaps(world)[0]['id']}/decision", json={"decision": "accepted"}, headers=h
        ).status_code
        == 404
    )


def test_the_database_itself_hides_other_projects(world):
    with db.session(world["app"], world["users"]["outsider"][0]) as conn:
        for table in ("document", "finding", "bid_check", "llm_call", "audit_event"):
            query = psycopg.sql.SQL("select count(*) as n from {} where project_id = %s").format(
                psycopg.sql.Identifier(table)
            )
            assert conn.execute(query, (world["project"],)).fetchone()["n"] == 0
    with db.session(world["app"]) as conn:  # no identity at all
        assert conn.execute("select count(*) as n from document").fetchone()["n"] == 0


def test_only_an_approver_who_did_not_run_the_check_can_decide(world):
    c, target = world["client"], gaps(world)[0]["id"]
    assert (
        c.post(
            f"/findings/{target}/decision", json={"decision": "accepted"}, headers=world["keys"]["analyst"]
        ).status_code
        == 403
    )
    done = c.post(
        f"/findings/{target}/decision",
        json={"decision": "accepted", "note": "Ask for a revised rating."},
        headers=world["keys"]["approver"],
    )
    assert done.status_code == 200 and done.json()["decided_by"] == world["users"]["approver"][0]
    again = c.post(
        f"/findings/{target}/decision", json={"decision": "rejected"}, headers=world["keys"]["approver"]
    )
    assert again.status_code == 409


def test_an_approver_cannot_approve_their_own_check(world):
    supplier = world["package"]["quotes"][1]["supplier"]
    mine = (
        world["client"]
        .post(
            f"/projects/{world['project']}/bid-checks",
            json={"supplier": supplier},
            headers=world["keys"]["approver"],
        )
        .json()
    )
    rows = (
        world["client"]
        .get(f"/bid-checks/{mine['id']}/findings?only_gaps=true", headers=world["keys"]["approver"])
        .json()
    )
    r = world["client"].post(
        f"/findings/{rows[0]['id']}/decision",
        json={"decision": "accepted"},
        headers=world["keys"]["approver"],
    )
    assert r.status_code == 403 and "ran the check" in r.json()["detail"]


def test_the_audit_log_cannot_be_rewritten(world):
    c, h = world["client"], world["keys"]["approver"]
    assert c.get(f"/projects/{world['project']}/audit", headers=h).json()["intact"]
    with (
        db.session(world["app"], world["users"]["approver"][0]) as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        conn.execute("update audit_event set action = 'nothing happened'")
    # Even someone with the owner's password leaves a visible break.
    with psycopg.connect(world["owner"]) as conn:
        second = conn.execute(
            "select id from audit_event where project_id = %s order by id offset 1 limit 1",
            (world["project"],),
        ).fetchone()[0]
        old = conn.execute("select detail from audit_event where id = %s", (second,)).fetchone()[0]
        conn.execute("""update audit_event set detail = '{"kind": "edited"}' where id = %s""", (second,))
    broken = c.get(f"/projects/{world['project']}/audit", headers=h).json()
    assert not broken["intact"] and broken["first_broken_event"] == second
    with psycopg.connect(world["owner"]) as conn:
        conn.execute(
            "update audit_event set detail = %s where id = %s", (psycopg.types.json.Jsonb(old), second)
        )


def test_comparison_adds_required_options_to_the_price(world):
    rows = {
        r["supplier"]: r
        for r in world["client"]
        .get(f"/projects/{world['project']}/comparison", headers=world["keys"]["analyst"])
        .json()
    }
    for q in world["package"]["quotes"]:
        options = sum(c.get("option_price", 0) for c in q["clauses"].values())
        assert float(rows[q["supplier"]]["total_price"]) == q["total_price"]
        assert float(rows[q["supplier"]]["levelled_price"]) == q["total_price"] + options


def test_usage_reports_cost_and_latency(world):
    rows = world["client"].get(f"/projects/{world['project']}/usage", headers=world["keys"]["analyst"]).json()
    assert {r["tag"] for r in rows} >= {"register", "check"}
    assert all(float(r["cost_usd"]) > 0 and r["latency_ms_p95"] >= r["latency_ms_p50"] for r in rows)


def test_a_spent_budget_stops_new_checks(world):
    with psycopg.connect(world["owner"]) as conn:
        conn.execute("update project set budget_usd = 0 where id = %s", (world["project"],))
    r = world["client"].post(
        f"/projects/{world['project']}/bid-checks", json={"supplier": "x"}, headers=world["keys"]["analyst"]
    )
    assert r.status_code == 429
    with psycopg.connect(world["owner"]) as conn:
        conn.execute("update project set budget_usd = 5 where id = %s", (world["project"],))
