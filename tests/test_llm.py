import json
import sys
from types import SimpleNamespace as NS

import pytest

from tieback.core.llm import FAST, LLM, LLMError

SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}}
ASK = {"tag": "t", "model": FAST, "system": "s", "user": "u", "schema": SCHEMA}


@pytest.fixture
def api(monkeypatch):
    sent = []

    class Client:
        def __init__(self):
            self.messages = self

        def create(self, **kwargs):
            sent.append(kwargs)
            return NS(
                content=[NS(type="tool_use", input={"ok": True})],
                usage=NS(input_tokens=1_000_000, output_tokens=500_000),
            )

    monkeypatch.setitem(sys.modules, "anthropic", NS(Anthropic=Client, APIError=RuntimeError))
    monkeypatch.setattr("time.sleep", lambda _: None)
    return sent


def test_a_live_call_is_priced_recorded_and_replayed(api, monkeypatch, tmp_path):
    monkeypatch.setenv("TIEBACK_PRICES", json.dumps({FAST: [2, 10]}))
    tape = tmp_path / "tape.jsonl"
    live = LLM("anthropic", tape)
    assert live.complete(**ASK) == {"ok": True}
    assert live.cost_usd == pytest.approx(7) and api[0]["tool_choice"] == {"type": "tool", "name": "answer"}
    again = LLM("replay", tape)
    assert again.complete(**ASK) == {"ok": True} and again.calls[0].replayed and len(api) == 1


def test_without_a_price_nothing_is_sent(api, monkeypatch):
    monkeypatch.delenv("TIEBACK_PRICES", raising=False)
    with pytest.raises(LLMError, match="TIEBACK_PRICES"):
        LLM("anthropic").complete(**ASK)
    assert api == []


def test_replay_never_guesses():
    with pytest.raises(LLMError, match="no recording"):
        LLM("replay").complete(**ASK)
