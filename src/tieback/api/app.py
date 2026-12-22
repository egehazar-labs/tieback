"""The service. Access rules and approvals are enforced in PostgreSQL; this layer carries the user's identity to it."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from tieback.bidcheck.check import check_quote
from tieback.bidcheck.price import total_price
from tieback.bidcheck.register import build_register
from tieback.core import db
from tieback.core.documents import RevisionError, in_force
from tieback.core.llm import LLM, Call, LLMError
from tieback.sites.analysis import analyse
from tieback.sites.model import Market, Site

app = FastAPI(
    title="Tieback",
    version="0.1.0",
    description="Every finding ties back to a clause. Every number ties back to a source.",
)
MAX_DOCUMENT = 600_000  # characters


def dsn() -> str:
    return os.environ["TIEBACK_DSN"]


@lru_cache
def cassette() -> Path | None:
    path = os.environ.get("TIEBACK_CASSETTE")
    return Path(path) if path else None


def current_user(authorization: Annotated[str, Header()] = "") -> int:
    scheme, _, key = authorization.partition(" ")
    if scheme.lower() == "bearer" and key:
        with db.session(dsn()) as conn:
            row = conn.execute("select id from authenticate(%s)", (db.hash_key(key),)).fetchone()
        if row:
            return row["id"]
    raise HTTPException(401, "a valid API key is required", {"WWW-Authenticate": "Bearer"})


User = Annotated[int, Depends(current_user)]


@app.exception_handler(psycopg.errors.InsufficientPrivilege)
def forbidden(_, exc: psycopg.Error) -> JSONResponse:
    return JSONResponse({"detail": exc.diag.message_primary}, 403)


@app.exception_handler(psycopg.errors.RaiseException)
def refused(_, exc: psycopg.Error) -> JSONResponse:
    return JSONResponse({"detail": exc.diag.message_primary}, 409)


@app.exception_handler(psycopg.errors.UniqueViolation)
def duplicate(_, exc: psycopg.Error) -> JSONResponse:
    return JSONResponse({"detail": "this document already exists in the project"}, 409)


def _project(conn: psycopg.Connection, project_id: int) -> dict:
    row = conn.execute("select * from project where id = %s", (project_id,)).fetchone()
    if not row:  # the same answer whether it does not exist or belongs to someone else
        raise HTTPException(404, "no such project")
    return row


class DocumentIn(BaseModel):
    kind: Literal["tender", "addendum", "quote"]
    body: str = Field(min_length=20, max_length=MAX_DOCUMENT)
    supplier: str | None = Field(default=None, max_length=200)
    position: int = Field(default=0, ge=0, le=99)


class CheckIn(BaseModel):
    supplier: str


class DecisionIn(BaseModel):
    decision: Literal["accepted", "rejected"]
    note: str = Field(default="", max_length=2000)


class SitesIn(BaseModel):
    sites: list[Site] = Field(min_length=2, max_length=20)
    market: Market = Market()
    slip_months: float = Field(default=6, ge=0, le=60)
    basis_points: float = Field(default=100, ge=-1000, le=2000)


@app.get("/health")
def health() -> dict:
    with db.session(dsn()) as conn:
        conn.execute("select 1")
    return {"status": "ok"}


@app.get("/projects")
def projects(user: User) -> list[dict]:
    with db.session(dsn(), user) as conn:
        return conn.execute(
            "select p.id, p.name, my_role(p.id) as role from project p order by id"
        ).fetchall()


@app.post("/projects/{project_id}/documents", status_code=201)
def add_document(project_id: int, doc: DocumentIn, user: User) -> dict:
    if (doc.kind == "quote") != (doc.supplier is not None):
        raise HTTPException(422, "a quote needs a supplier, and only a quote has one")
    with db.session(dsn(), user) as conn:
        _project(conn, project_id)
        row = conn.execute(
            "insert into document (project_id, kind, supplier, position, body, added_by) values (%s, %s, %s, %s, %s, me()) returning id",
            (project_id, doc.kind, doc.supplier, doc.position, doc.body),
        ).fetchone()
        db.record(
            conn,
            project_id,
            "document added",
            {"document": row["id"], "kind": doc.kind, "supplier": doc.supplier},
        )
    return row


@app.post("/projects/{project_id}/bid-checks", status_code=201)
def run_check(project_id: int, body: CheckIn, user: User) -> dict:
    with db.session(dsn(), user) as conn:
        project = _project(conn, project_id)
        spent = conn.execute(
            "select coalesce(sum(cost_usd), 0) as usd from llm_call where project_id = %s", (project_id,)
        ).fetchone()["usd"]
        if spent >= project["budget_usd"]:
            raise HTTPException(429, f"the project's model budget of ${project['budget_usd']} is used up")
        docs = conn.execute(
            "select * from document where project_id = %s and kind <> 'quote' order by kind desc, position",
            (project_id,),
        ).fetchall()
        tender = next((d["body"] for d in docs if d["kind"] == "tender"), None)
        # Only the named supplier's offer is read. One bidder's text never enters a prompt about another.
        quote = conn.execute(
            "select * from document where project_id = %s and kind = 'quote' and supplier = %s order by id desc limit 1",
            (project_id, body.supplier),
        ).fetchone()
    if tender is None or quote is None:
        raise HTTPException(409, "the project needs a tender and a quote from this supplier first")

    calls: list[Call] = []
    llm = LLM(cassette=cassette(), on_call=calls.append)
    try:
        # No database connection is held while a model is thinking.
        register = in_force(build_register(llm, tender, [d["body"] for d in docs if d["kind"] == "addendum"]))
        findings = check_quote(llm, [c for c in register if c.number[0] != "1"], quote["body"])
    except RevisionError as e:
        raise HTTPException(422, f"the addenda do not fit the tender: {e}") from e
    except LLMError as e:
        raise HTTPException(503, f"the model did not answer: {e}") from e
    finally:
        with db.session(dsn(), user) as conn:
            for c in calls:
                conn.execute(
                    "insert into llm_call (project_id, tag, model, input_tokens, output_tokens, cost_usd, latency_ms) values (%s,%s,%s,%s,%s,%s,%s)",
                    (project_id, c.tag, c.model, c.input_tokens, c.output_tokens, c.cost_usd, c.latency_ms),
                )

    with db.session(dsn(), user) as conn:
        check = conn.execute(
            "insert into bid_check (project_id, document_id, supplier, total_price, run_by) values (%s, %s, %s, %s, me()) returning id",
            (project_id, quote["id"], body.supplier, total_price(quote["body"])),
        ).fetchone()["id"]
        for f in findings:
            conn.execute(
                "insert into finding (project_id, check_id, clause, title, requirement, source, verdict, passage, against, reason, outdated, option_price) "
                "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    project_id,
                    check,
                    f.clause,
                    f.title,
                    f.requirement,
                    f.source,
                    f.verdict,
                    f.passage,
                    f.against,
                    f.reason,
                    f.outdated,
                    f.option_price,
                ),
            )
        gaps = [f.clause for f in findings if f.is_gap]
        db.record(
            conn, project_id, "quote checked", {"check": check, "supplier": body.supplier, "gaps": gaps}
        )
    return {"id": check, "supplier": body.supplier, "clauses": len(findings), "gaps": gaps}


@app.get("/bid-checks/{check_id}/findings")
def findings(check_id: int, user: User, only_gaps: bool = False) -> list[dict]:
    with db.session(dsn(), user) as conn:
        rows = conn.execute(
            "select * from finding where check_id = %s and (not %s or verdict <> 'met') order by string_to_array(clause, '.')::int[]",
            (check_id, only_gaps),
        ).fetchall()
    if not rows:
        raise HTTPException(404, "no such check")
    return rows


@app.post("/findings/{finding_id}/decision")
def decide(finding_id: int, body: DecisionIn, user: User) -> dict:
    with db.session(dsn(), user) as conn:
        row = conn.execute(
            "update finding set decision = %s, note = %s where id = %s returning id, project_id, clause, decision, decided_by",
            (body.decision, body.note, finding_id),
        ).fetchone()
        if not row:
            raise HTTPException(404, "no such finding")
        db.record(
            conn,
            row["project_id"],
            f"finding {body.decision}",
            {"finding": finding_id, "clause": row["clause"], "note": body.note},
        )
    return row


@app.get("/projects/{project_id}/comparison")
def comparison(project_id: int, user: User) -> list[dict]:
    with db.session(dsn(), user) as conn:
        _project(conn, project_id)
        return conn.execute(
            "select * from bid_comparison where project_id = %s order by levelled_price", (project_id,)
        ).fetchall()


@app.get("/projects/{project_id}/usage")
def usage(project_id: int, user: User) -> list[dict]:
    with db.session(dsn(), user) as conn:
        _project(conn, project_id)
        return conn.execute(
            "select * from model_usage where project_id = %s order by cost_usd desc", (project_id,)
        ).fetchall()


@app.get("/projects/{project_id}/audit")
def audit(project_id: int, user: User) -> dict:
    with db.session(dsn(), user) as conn:
        _project(conn, project_id)
        broken = conn.execute("select first_broken_event(%s) as id", (project_id,)).fetchone()["id"]
        events = conn.execute(
            "select id, actor, action, detail, at, seal from audit_event where project_id = %s order by id",
            (project_id,),
        ).fetchall()
    return {"intact": broken is None, "first_broken_event": broken, "events": events}


@app.post("/sites/analysis")
def sites(body: SitesIn, user: User) -> dict:
    return analyse(
        body.sites,
        {s.name: {} for s in body.sites},
        body.market,
        slip=body.slip_months,
        basis_points=body.basis_points,
    )
