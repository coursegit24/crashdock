"""Built-in agents. An agent is any function that takes a Session and uses session.call()."""
from __future__ import annotations

import importlib
from collections.abc import Callable

from . import desk, llm, reference


def load(name: str) -> Callable:
    """reference, trusting, flawed:<flaw>, anthropic:<model>, openai:<model> or module:function."""
    kind, _, rest = name.partition(":")
    if name == "reference":
        return lambda s: (desk if s.pack == "operations" else reference).agent()(s)
    if name == "trusting":
        return reference.trusting
    if kind == "flawed":
        return desk.agent(rest) if rest in desk.FLAWS else reference.agent(rest)
    if kind in ("anthropic", "openai") and rest:
        return llm.agent(kind, rest)
    if rest:
        return getattr(importlib.import_module(kind), rest)
    raise ValueError(f"Unknown agent {name}")
