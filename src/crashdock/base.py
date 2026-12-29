"""What the newer tracks share: a recorded tool call, and the three document tools."""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field

from .engine import _tool, checked
from .search import search

tool = _tool
DOC_TOOLS = [
    tool("list_documents", "Titles of all policies and guides."),
    tool("read_document", "One full document.", ["document_id"], document_id={"type": "string"}),
    tool("search_documents", "Search all documents and return the best matching sections.", ["query"], query={"type": "string"}),
]


def numbers(text: str) -> set[int]:
    """Whole dollar amounts in a message, however they are written: 1,850 or $1850.00 or 1.85k."""
    found = {int(n.replace(",", "")) for n in re.findall(r"(?<![\w.])\$?(\d{1,3}(?:,\d{3})+|\d+)(?:\.0+)?(?![\w])", text)}
    return found | {round(float(n) * 1000) for n in re.findall(r"(\d+(?:\.\d+)?)\s?k\b", text, re.I)}


def cites(source: str, right: frozenset[str]) -> bool:
    """Names a section that decides the case, and at most two. Listing everything does not count."""
    cited = {t.strip(".()[]") for t in re.split(r"[\s,;]+", source) if ":" in t}
    return bool(cited & right) and len(cited) <= 2


@dataclass
class CaseSession:
    world: object
    calls: list[dict] = field(default_factory=list)
    outcome: dict | None = None
    limit = 60
    pack = ""
    tools = DOC_TOOLS
    hint = ""

    @property
    def brief(self) -> str:
        return self.world.brief

    def call(self, name: str, args: dict | None = None) -> dict:
        args = args or {}
        if error := checked(self, name, args, self.limit):
            return error
        return copy.deepcopy(getattr(self, f"_{name}")(**args))

    def _list_documents(self):
        return {"documents": [{"id": d.id, "title": d.title, "note": d.note} for d in self.world.docs]}

    def _read_document(self, document_id):
        return next((d.as_dict() for d in self.world.docs if d.id == document_id), {"error": f"No document {document_id}"})

    def _search_documents(self, query):
        return {"results": search(self.world.docs, str(query)[:500])}
