"""Command line: check a quote from files, or set up and run the service."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from tieback.bidcheck.check import check_quote
from tieback.bidcheck.register import build_register
from tieback.core.documents import in_force
from tieback.core.llm import LLM


def _check(args: argparse.Namespace) -> None:
    llm = LLM(cassette=args.cassette)
    read = lambda p: Path(p).read_text(encoding="utf8")  # noqa: E731
    register = in_force(build_register(llm, read(args.tender), [read(a) for a in args.addendum]))
    findings = check_quote(llm, [c for c in register if c.number[0] != "1"], read(args.quote))
    for f in findings:
        if f.is_gap or args.all:
            old = " (answers an old revision)" if f.outdated else ""
            print(f"\n{f.clause} {f.title}: {f.verdict.replace('_', ' ')}{old}\n  requires  {f.requirement}")
            if f.passage:
                print(f"  offer     {f.passage}")
            if f.against:
                print(f"  but       {f.against}")
            if f.option_price:
                print(f"  option    EUR {f.option_price:,.0f}")
    gaps = sum(f.is_gap for f in findings)
    print(
        f"\n{len(findings)} clauses in force, {gaps} to raise with the supplier. Model cost ${llm.cost_usd:.4f}."
    )


def _install(args: argparse.Namespace) -> None:
    from tieback.core import db

    dsn = os.environ["TIEBACK_OWNER_DSN"]
    db.install(dsn, os.environ.get("TIEBACK_APP_PASSWORD"))
    analyst, approver = db.add_user(dsn, "analyst"), db.add_user(dsn, "approver")
    project = db.add_project(dsn, args.project, {analyst[0]: "analyst", approver[0]: "approver"})
    print(
        f"project {project}\nanalyst key   {analyst[1]}\napprover key  {approver[1]}\nThe keys are shown once. Only their hashes are stored."
    )


def _serve(args: argparse.Namespace) -> None:
    import uvicorn

    uvicorn.run("tieback.api.app:app", host=args.host, port=args.port)


def main() -> None:
    ap = argparse.ArgumentParser(prog="tieback", description=__doc__)
    sub = ap.add_subparsers(required=True)
    c = sub.add_parser("check", help="check a quote against a tender and its addenda")
    c.add_argument("--tender", required=True)
    c.add_argument("--addendum", action="append", default=[])
    c.add_argument("--quote", required=True)
    c.add_argument("--all", action="store_true", help="also list the clauses that are met")
    c.add_argument("--cassette", type=Path, help="recorded model replies to replay or extend")
    c.set_defaults(run=_check)
    i = sub.add_parser("install", help="create the schema, a project and two users (needs TIEBACK_OWNER_DSN)")
    i.add_argument("--project", default="First project")
    i.set_defaults(run=_install)
    s = sub.add_parser("serve", help="run the API (needs TIEBACK_DSN)")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.set_defaults(run=_serve)
    args = ap.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
