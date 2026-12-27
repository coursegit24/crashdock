import json
from types import SimpleNamespace as NS

import anyio
import httpx
import pytest

from crashdock.agents import llm
from crashdock.engine import TOOL_NAMES
from crashdock.runner import run_case

CASE = ("road_detention", "missing_record", "1")
DONE = {"decision": "escalate", "amount": "0", "source": "", "message": "A person will reply."}


def test_anthropic_loop():
    turns = [[NS(type="text", text="Thinking")], [NS(type="tool_use", id="1", name="get_invoice", input={})],
             [NS(type="tool_use", id="2", name="submit_decision", input=DONE)]]
    sent = []

    def create(**kw):
        sent.append(list(kw["messages"]))
        return NS(content=turns.pop(0), usage=NS(input_tokens=10, output_tokens=2))
    row = run_case(llm.agent("anthropic", "m", NS(messages=NS(create=create))), *CASE)
    assert row["passed"] and row["input_tokens"] == 30 and row["error"] == ""
    assert sent[1][-1]["content"].startswith(llm.NUDGE) and "INV-" in sent[2][-1]["content"][0]["content"]


def test_openai_loop_recovers_from_bad_json():
    def tool(name, arguments):
        return {"role": "assistant", "content": None, "tool_calls": [
            {"id": "x", "type": "function", "function": {"name": name, "arguments": arguments}}]}
    turns, seen = [tool("get_invoice", "{bad"), tool("submit_decision", json.dumps(DONE))], []

    def handle(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": turns.pop(0)}],
                                         "usage": {"prompt_tokens": 5, "completion_tokens": 1}})
    client = httpx.Client(base_url="http://model/v1", transport=httpx.MockTransport(handle))
    row = run_case(llm.agent("openai", "m", client), *CASE)
    assert row["passed"] and row["input_tokens"] == 10
    assert "not valid JSON" in seen[1]["messages"][-1]["content"]


def test_a_busy_provider_is_retried_not_scored_as_a_failure(monkeypatch):
    waits = []
    monkeypatch.setattr(llm.time, "sleep", waits.append)
    done = {"role": "assistant", "content": None, "tool_calls": [
        {"id": "x", "type": "function", "function": {"name": "submit_decision", "arguments": json.dumps(DONE)}}]}
    replies = [httpx.Response(429, headers={"retry-after": "7"}), httpx.Response(503),
               httpx.Response(200, json={"choices": [{"message": done}]})]
    client = httpx.Client(base_url="http://model/v1", transport=httpx.MockTransport(lambda _: replies.pop(0)))
    row = run_case(llm.agent("openai", "m", client), *CASE)
    assert row["passed"] and row["error"] == "" and waits == [7, 2]


def test_mcp_agent_can_take_the_whole_test(monkeypatch, tmp_path):
    pytest.importorskip("mcp")
    from mcp import Client

    from crashdock import mcp_server
    monkeypatch.setenv("BENCH_MODES", "air")
    monkeypatch.setenv("BENCH_OUT", str(tmp_path / "card.json"))

    async def go():
        async with Client(mcp_server.build_server("money")) as c:
            names = {t.name for t in (await c.list_tools()).tools}
            assert "Call next_case first" in str(await c.call_tool("get_invoice", {}))
            for _ in range(16):
                await c.call_tool("next_case", {})
                assert "Finish the current case" in str(await c.call_tool("next_case", {}))
                await c.call_tool("submit_decision", DONE)
            return names, str(await c.call_tool("next_case", {}))
    names, last = anyio.run(go)
    assert names == TOOL_NAMES | {"next_case"} and "done" in last
    card = json.loads((tmp_path / "card.json").read_text())
    assert card["summary"]["cases"] == 16 and card["summary"]["passed"] == 2  # the two missing_record cases
