"""Turns a tender and its addenda into the register of clauses in force.

A model reads each addendum into explicit instructions. Code applies them, and refuses any instruction that does
not fit the document, so a misread addendum stops the run instead of silently changing a requirement.
"""

from __future__ import annotations

from tieback.core.documents import Change, Clause, apply_changes, parse_clauses
from tieback.core.llm import FAST, LLM

SYSTEM = (
    "You read addenda to tender documents and list the changes they make to numbered clauses. "
    "You copy wording exactly. Questions and answers that change nothing are not changes."
)
SCHEMA = {
    "type": "object",
    "properties": {
        "changes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "op": {"enum": ["replace", "substitute", "delete", "add"]},
                    "clause": {"type": "string", "description": "clause number, for example 4.2"},
                    "title": {"type": "string", "description": "for add: the title of the new clause"},
                    "text": {
                        "type": "string",
                        "description": "for replace and add: the full new clause text",
                    },
                    "find": {"type": "string", "description": "for substitute: the words being replaced"},
                    "put": {"type": "string", "description": "for substitute: the words put in their place"},
                },
                "required": ["op", "clause"],
            },
        }
    },
    "required": ["changes"],
}
PROMPT = """List every change this addendum makes.

replace: a whole clause gets new text.
substitute: some words inside a clause are swapped for others.
delete: a clause is removed and not replaced.
add: a new clause is introduced.

<addendum>
{addendum}
</addendum>"""


def build_register(llm: LLM, tender: str, addenda: list[str], *, model: str = FAST) -> dict[str, Clause]:
    clauses = parse_clauses(tender)
    for n, text in enumerate(addenda, 1):
        reply = llm.complete(
            tag="register", model=model, system=SYSTEM, user=PROMPT.format(addendum=text), schema=SCHEMA
        )
        changes = [Change(**{k: v for k, v in c.items() if v is not None}) for c in reply["changes"]]
        apply_changes(clauses, changes, f"Addendum {n}")
    return clauses
