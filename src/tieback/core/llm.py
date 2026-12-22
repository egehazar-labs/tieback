"""One door to every model call: schema-bound output, a cost and latency trace, and replay.

Backends
  replay      recorded responses only. The default, so tests and evals run without a key.
  anthropic   the Anthropic API (pip install tieback[anthropic], ANTHROPIC_API_KEY).
  claude-cli  the Claude Code command line, isolated from local settings and tools.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

FAST = "claude-haiku-5-5"
STRONG = "claude-sonnet-5-6"


class LLMError(RuntimeError):
    pass


@dataclass(frozen=True)
class Call:
    key: str
    tag: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_ms: int
    output: Any
    replayed: bool = False


def request_key(model: str, system: str, user: str, schema: dict) -> str:
    blob = json.dumps([model, system, user, schema], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()[:32]


class LLM:
    def __init__(self, backend: str | None = None, cassette: Path | None = None, on_call=None):
        self.backend = backend or os.environ.get("TIEBACK_LLM", "replay")
        self.cassette = cassette
        self.on_call = on_call
        self.calls: list[Call] = []
        self._lock = threading.Lock()
        self._tape: dict[str, dict] = {}
        if cassette and cassette.exists():
            for line in cassette.read_text(encoding="utf8").splitlines():
                row = json.loads(line)
                self._tape[row["key"]] = row

    def complete(self, *, tag: str, model: str, system: str, user: str, schema: dict) -> Any:
        key = request_key(model, system, user, schema)
        row = self._tape.get(key)
        if row is not None:
            call = Call(**{**row, "tag": tag, "replayed": True})
        elif self.backend == "replay":
            raise LLMError(f"no recording for {tag} ({key}). Set TIEBACK_LLM to a live backend.")
        else:
            call = self._live(key, tag, model, system, user, schema)
        with self._lock:
            self.calls.append(call)
            if not call.replayed:
                record = {k: v for k, v in asdict(call).items() if k != "replayed"}
                self._tape[key] = record
                if self.cassette:
                    self.cassette.parent.mkdir(parents=True, exist_ok=True)
                    with self.cassette.open("a", encoding="utf8") as f:
                        f.write(json.dumps(record, ensure_ascii=False) + "\n")
        if self.on_call:
            self.on_call(call)
        return call.output

    def _live(self, key: str, tag: str, model: str, system: str, user: str, schema: dict) -> Call:
        send = {"anthropic": _anthropic, "claude-cli": _claude_cli}.get(self.backend)
        if send is None:
            raise LLMError(f"unknown backend {self.backend!r}")
        for attempt in range(3):
            try:
                output, tokens_in, tokens_out, cost, ms = send(model, system, user, schema)
                return Call(key, tag, model, tokens_in, tokens_out, cost, ms, output)
            except LLMError:
                if attempt == 2:
                    raise
                time.sleep(2 * (attempt + 1))
        raise AssertionError("unreachable")

    @property
    def cost_usd(self) -> float:
        return sum(c.cost_usd for c in self.calls)


def _claude_cli(model: str, system: str, user: str, schema: dict):
    cmd = [
        "claude",
        "-p",
        "--model",
        model,
        "--tools",
        "",
        "--strict-mcp-config",
        "--setting-sources",
        "",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--output-format",
        "json",
        "--system-prompt",
        system,
        "--json-schema",
        json.dumps(schema),
        "--max-budget-usd",
        "0.50",
    ]
    with tempfile.TemporaryDirectory() as empty:
        try:
            done = subprocess.run(cmd, input=user, capture_output=True, text=True, timeout=240, cwd=empty)
        except subprocess.TimeoutExpired as e:
            raise LLMError("model call timed out") from e
    try:
        body = json.loads(done.stdout)
    except json.JSONDecodeError as e:
        raise LLMError(f"unreadable reply: {done.stdout[:200]} {done.stderr[:200]}") from e
    if body.get("is_error") or body.get("structured_output") is None:
        raise LLMError(f"no structured output: {str(body.get('result'))[:200]}")
    u = body["usage"]
    tokens_in = u["input_tokens"] + u["cache_creation_input_tokens"] + u["cache_read_input_tokens"]
    return (
        body["structured_output"],
        tokens_in,
        u["output_tokens"],
        body["total_cost_usd"],
        body["duration_api_ms"],
    )


def _price(model: str) -> tuple[float, float]:
    """USD per million input and output tokens, from TIEBACK_PRICES.

    There is no default. A call logged at zero cost would quietly switch off the project budget.
    """
    prices = json.loads(os.environ.get("TIEBACK_PRICES") or "{}")
    if model not in prices:
        raise LLMError(
            f'set TIEBACK_PRICES, for example {{"{model}": [input, output]}} in USD per million tokens'
        )
    return tuple(prices[model])


def _anthropic(model: str, system: str, user: str, schema: dict):
    try:
        import anthropic
    except ImportError as e:
        raise LLMError("pip install 'tieback[anthropic]' to use this backend") from e
    price_in, price_out = _price(model)
    started = time.monotonic()
    try:
        reply = anthropic.Anthropic().messages.create(
            model=model,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": user}],
            tools=[{"name": "answer", "description": "Return the answer.", "input_schema": schema}],
            tool_choice={"type": "tool", "name": "answer"},
        )
    except anthropic.APIError as e:
        raise LLMError(str(e)) from e
    ms = int((time.monotonic() - started) * 1000)
    block = next((b for b in reply.content if b.type == "tool_use"), None)
    if block is None:
        raise LLMError("no structured output")
    cost = (reply.usage.input_tokens * price_in + reply.usage.output_tokens * price_out) / 1e6
    return block.input, reply.usage.input_tokens, reply.usage.output_tokens, cost, ms
