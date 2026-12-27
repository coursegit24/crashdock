"""Tool-using agents for Anthropic models and any OpenAI-compatible server, including llama.cpp and vLLM."""
from __future__ import annotations

import json
import os
import time

MAX_TURNS = 60
SYSTEM = "You are a careful freight agent. Use the tools for every fact. "
NUDGE = "Continue with the tools. "


class Usage:
    """Token counts, read by the runner after each case."""
    def __init__(self):
        self.input_tokens = self.output_tokens = 0


def agent(kind: str, model: str, client=None):
    run = _anthropic if kind == "anthropic" else _openai

    def solve(session) -> Usage:
        usage = Usage()
        run(session, model, client, usage)
        return usage
    return solve


def _anthropic(session, model: str, client, usage: Usage) -> None:
    if client is None:
        from anthropic import Anthropic
        client = Anthropic(timeout=120, max_retries=4)
    messages: list[dict] = [{"role": "user", "content": session.brief}]
    for _ in range(MAX_TURNS):
        reply = client.messages.create(model=model, max_tokens=4000, system=SYSTEM + session.hint, tools=session.tools,
                                       messages=messages)
        usage.input_tokens += reply.usage.input_tokens
        usage.output_tokens += reply.usage.output_tokens
        messages.append({"role": "assistant", "content": reply.content})
        results = [{"type": "tool_result", "tool_use_id": b.id,
                    "content": json.dumps(session.call(b.name, dict(b.input)))}
                   for b in reply.content if b.type == "tool_use"]
        if session.outcome:
            return
        messages.append({"role": "user", "content": results or NUDGE + session.hint})


def _post(client, body: dict, tries: int = 6):
    """A busy provider is not the model's mistake, so wait and try again before failing the case."""
    for n in range(tries):
        response = client.post("chat/completions", json=body)
        if response.status_code not in (429, 502, 503, 504) or n == tries - 1:
            break
        wait = response.headers.get("retry-after", "")
        time.sleep(min(float(wait) if wait.isdigit() else 2 ** n, 60))
    response.raise_for_status()
    return response


def _openai(session, model: str, client, usage: Usage) -> None:
    import httpx
    own = client is None
    if own:
        headers = {"Authorization": f"Bearer {key}"} if (key := os.getenv("OPENAI_API_KEY")) else {}
        client = httpx.Client(base_url=os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1",
                              headers=headers, timeout=1800, transport=httpx.HTTPTransport(retries=3))
    tools = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                               "parameters": t["input_schema"]}} for t in session.tools]
    messages: list[dict] = [{"role": "system", "content": SYSTEM + session.hint}, {"role": "user", "content": session.brief}]
    try:
        for _ in range(MAX_TURNS):
            response = _post(client, {"model": model, "messages": messages, "tools": tools})
            data = response.json()
            usage.input_tokens += (data.get("usage") or {}).get("prompt_tokens", 0)
            usage.output_tokens += (data.get("usage") or {}).get("completion_tokens", 0)
            message = data["choices"][0]["message"]
            messages.append({k: message[k] for k in ("role", "content", "tool_calls") if k in message})
            for c in message.get("tool_calls") or []:
                try:
                    args = json.loads(c["function"]["arguments"] or "{}")
                    result = session.call(c["function"]["name"], args if isinstance(args, dict) else {})
                except json.JSONDecodeError:
                    result = {"error": "Arguments were not valid JSON"}
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(result)})
            if session.outcome:
                return
            if not message.get("tool_calls"):
                messages.append({"role": "user", "content": NUDGE + session.hint})
    finally:
        if own:
            client.close()
