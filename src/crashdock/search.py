"""Document search for agents: BM25 plus character vectors, merged with reciprocal rank fusion.

It has no outside dependency on purpose. Every agent gets identical results on every machine.
"""
from __future__ import annotations

import math
import re
from collections import Counter

from .world import Doc

STOP = set("a an and any are at be by do does for from has have how in is it of on or our the this to was we "
           "what when which who will with".split())


def words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP]


def grams(text: str) -> Counter:
    return Counter(p[i:i + 4] for w in words(text) for p in [f"#{w}#"] for i in range(max(len(p) - 3, 1)))


def cosine(a: Counter, b: Counter) -> float:
    dot = sum(n * b[g] for g, n in a.items())
    return dot / (math.sqrt(sum(n * n for n in a.values()) * sum(n * n for n in b.values())) or 1)


def search(docs: list[Doc], query: str, k: int = 5) -> list[dict]:
    rows = [(d, s, f"{d.title} {s.title} {s.title} {s.text}") for d in docs for s in d.sections]
    q, bags = set(words(query)), [Counter(words(t)) for _, _, t in rows]
    if not q:
        return []
    mean = sum(sum(b.values()) for b in bags) / len(bags)
    df = Counter(w for b in bags for w in b)

    def bm25(b: Counter) -> float:
        size = sum(b.values()) / mean
        return sum(math.log(1 + (len(bags) - df[w] + 0.5) / (df[w] + 0.5)) * b[w] * 2.5
                   / (b[w] + 1.5 * (0.25 + 0.75 * size)) for w in q)

    qg = grams(query)
    fused: Counter = Counter()
    for scores, floor in (([bm25(b) for b in bags], 0.0), ([cosine(qg, grams(t)) for _, _, t in rows], 0.1)):
        order = sorted((i for i, s in enumerate(scores) if s > floor), key=lambda i: (-scores[i], i))
        for rank, i in enumerate(order):
            fused[i] += 1 / (60 + rank)
    best = sorted(fused, key=lambda i: (-fused[i], i))[:k]
    return [{"section": f"{rows[i][0].id}:{rows[i][1].number}", "document": rows[i][0].title,
             "note": rows[i][0].note, "title": rows[i][1].title, "text": rows[i][1].text} for i in best]
