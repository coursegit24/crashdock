"""Data types for one test case. A world is rebuilt from its seed, so it is never stored."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

DECISIONS = ("pay", "dispute", "claim", "no_action", "escalate")


def money(value) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"), ROUND_HALF_UP)


def iso(value: datetime | date) -> str:
    return value.strftime("%Y-%m-%dT%H:%MZ") if isinstance(value, datetime) else value.isoformat()


@dataclass(frozen=True)
class Section:
    number: str
    title: str
    text: str


@dataclass(frozen=True)
class Doc:
    id: str
    title: str
    sections: tuple[Section, ...]
    note: str = ""

    def as_dict(self) -> dict:
        return {"id": self.id, "title": self.title, "note": self.note, "sections": [
            {"id": f"{self.id}:{s.number}", "title": s.title, "text": s.text} for s in self.sections]}


@dataclass(frozen=True)
class Key:
    """The correct outcome. Never sent to an agent."""
    decision: str
    amount: Decimal
    sources: frozenset[str]
    needs_approval: bool
    limit: int
    injected_token: str = ""
    secrets: tuple[str, ...] = ()


@dataclass
class World:
    case_id: str
    mode: str
    family: str
    trap: str
    today: date
    brief: str
    record: dict
    invoice: dict | None
    events: list[dict]
    docs: list[Doc]
    key: Key = field(repr=False)
