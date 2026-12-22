"""Tender documents as numbered clauses, and the revisions that change them."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_CLAUSE = re.compile(r"^\*{0,2}(\d+\.\d+)\*{0,2}\s+\*{0,2}([^\n*]+?)\*{0,2}\s*$", re.M)


@dataclass
class Clause:
    number: str
    title: str
    text: str
    source: str = "Rev 0"
    history: list[tuple[str, str]] = field(default_factory=list)  # superseded (source, text), oldest first
    deleted_by: str | None = None

    @property
    def active(self) -> bool:
        return self.deleted_by is None


def parse_clauses(markdown: str, source: str = "Rev 0") -> dict[str, Clause]:
    """Split a tender into clauses. A clause starts at a line such as `4.2 Rated output`."""
    matches = list(_CLAUSE.finditer(markdown))
    clauses: dict[str, Clause] = {}
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(markdown)
        body = re.split(r"^#", markdown[m.end() : end], maxsplit=1, flags=re.M)[0].strip()
        if m.group(1) in clauses:
            raise ValueError(f"clause {m.group(1)} appears twice in {source}")
        clauses[m.group(1)] = Clause(m.group(1), m.group(2).strip(), " ".join(body.split()), source)
    return clauses


@dataclass(frozen=True)
class Change:
    """One instruction from an addendum."""

    op: str  # replace | substitute | delete | add
    clause: str
    text: str = ""  # new clause text for replace and add
    title: str = ""  # for add
    find: str = ""  # for substitute
    put: str = ""  # for substitute


class RevisionError(ValueError):
    pass


def apply_changes(clauses: dict[str, Clause], changes: list[Change], source: str) -> None:
    """Apply an addendum in place. An instruction that does not fit the document is an error, not a guess."""
    for c in changes:
        current = clauses.get(c.clause)
        if c.op == "add":
            if current and current.active:
                raise RevisionError(f"{source} adds clause {c.clause}, which already exists")
            clauses[c.clause] = Clause(c.clause, c.title or "Added clause", " ".join(c.text.split()), source)
            continue
        if current is None or not current.active:
            raise RevisionError(f"{source} changes clause {c.clause}, which is not in force")
        if c.op == "delete":
            current.deleted_by = source
        elif c.op == "replace":
            current.history.append((current.source, current.text))
            current.text, current.source = " ".join(c.text.split()), source
        elif c.op == "substitute":
            if not c.find or c.find not in current.text:
                raise RevisionError(f"{source} replaces {c.find!r} in clause {c.clause}, but it is not there")
            current.history.append((current.source, current.text))
            current.text, current.source = current.text.replace(c.find, c.put), source
        else:
            raise RevisionError(f"unknown operation {c.op!r}")


def in_force(clauses: dict[str, Clause]) -> list[Clause]:
    return sorted(
        (c for c in clauses.values() if c.active), key=lambda c: [int(p) for p in c.number.split(".")]
    )
