"""Deterministic matching: exact and synonym aliases, ambiguity as candidates, fuzzy as candidates.

The matcher never returns a "match" from fuzzy scoring, and never picks between items that share an alias.
See docs/matching.md and docs/adr/0002-matching-approach.md.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Literal

from rapidfuzz import fuzz, process

from app.normalise import normalise

FUZZY_MIN_SCORE = 78.0
AUTOCOMPLETE_MIN_SCORE = 70.0
MAX_CANDIDATES = 5

Status = Literal["match", "candidates", "unknown"]
Method = Literal["exact", "synonym", "ambiguous_alias", "fuzzy", "product_name"]


@dataclass(frozen=True)
class ItemRecord:
    id: str
    name: str
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class Candidate:
    item_id: str
    score: float
    method: Method
    matched_alias: str


@dataclass(frozen=True)
class MatchResult:
    status: Status
    query: str
    item_id: str | None = None
    candidates: tuple[Candidate, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Suggestion:
    item_id: str
    name: str
    matched_alias: str


class Index:
    def __init__(self, items: Iterable[ItemRecord]) -> None:
        self.items: dict[str, ItemRecord] = {}
        self._alias_items: dict[str, set[str]] = defaultdict(set)
        for item in items:
            self.items[item.id] = item
            for raw in (item.name, *item.aliases):
                alias = normalise(raw)
                if alias:
                    self._alias_items[alias].add(item.id)
        self._aliases: list[str] = sorted(self._alias_items)

    def aliases_for(self, item_id: str) -> list[str]:
        return sorted(a for a, ids in self._alias_items.items() if item_id in ids)

    def match(self, query: str) -> MatchResult:
        q = normalise(query)
        if not q:
            return MatchResult(status="unknown", query=q)

        ids = self._alias_items.get(q)
        if ids and len(ids) == 1:
            (item_id,) = ids
            name_norm = normalise(self.items[item_id].name)
            method: Method = "exact" if q == name_norm else "synonym"
            return MatchResult(
                status="match",
                query=q,
                item_id=item_id,
                candidates=(Candidate(item_id, 100.0, method, q),),
            )
        if ids:
            cands = tuple(Candidate(i, 100.0, "ambiguous_alias", q) for i in sorted(ids))
            return MatchResult(status="candidates", query=q, candidates=cands)

        best: dict[str, Candidate] = {}
        for alias, score, _ in process.extract(
            q, self._aliases, scorer=fuzz.WRatio, limit=30, score_cutoff=FUZZY_MIN_SCORE
        ):
            for item_id in self._alias_items[alias]:
                if item_id not in best or score > best[item_id].score:
                    best[item_id] = Candidate(item_id, float(score), "fuzzy", alias)
        if not best:
            return MatchResult(status="unknown", query=q)
        ranked = sorted(best.values(), key=lambda c: (-c.score, c.item_id))[:MAX_CANDIDATES]
        return MatchResult(status="candidates", query=q, candidates=tuple(ranked))

    def map_product_name(self, name: str) -> MatchResult:
        """Map a product name to items by the longest alias contained in it.

        A product name is a label, not a query, so this uses containment and never returns
        fuzzy matches. One item means "match"; several items means "candidates".
        """
        padded = f" {normalise(name)} "
        if padded.strip() == "":
            return MatchResult(status="unknown", query="")
        hits = [a for a in self._aliases if f" {a} " in padded]
        if not hits:
            return MatchResult(status="unknown", query=padded.strip())
        longest = max(len(a.split()) for a in hits)
        top = [a for a in hits if len(a.split()) == longest]
        ids = sorted({i for a in top for i in self._alias_items[a]})
        if len(ids) == 1:
            alias = next(a for a in top if ids[0] in self._alias_items[a])
            return MatchResult(
                status="match",
                query=padded.strip(),
                item_id=ids[0],
                candidates=(Candidate(ids[0], 100.0, "product_name", alias),),
            )
        cands = tuple(
            Candidate(i, 100.0, "ambiguous_alias", next(a for a in top if i in self._alias_items[a]))
            for i in ids[:MAX_CANDIDATES]
        )
        return MatchResult(status="candidates", query=padded.strip(), candidates=cands)

    def autocomplete(self, query: str, allowed_item_ids: set[str], limit: int) -> list[Suggestion]:
        q = normalise(query)
        if not q:
            return []
        out: dict[str, Suggestion] = {}
        for alias in self._aliases:
            if alias.startswith(q):
                for item_id in sorted(self._alias_items[alias]):
                    if item_id in allowed_item_ids and item_id not in out:
                        out[item_id] = Suggestion(item_id, self.items[item_id].name, alias)
        if len(out) < limit:
            for alias, _score, _ in process.extract(
                q, self._aliases, scorer=fuzz.WRatio, limit=30, score_cutoff=AUTOCOMPLETE_MIN_SCORE
            ):
                for item_id in sorted(self._alias_items[alias]):
                    if item_id in allowed_item_ids and item_id not in out:
                        out[item_id] = Suggestion(item_id, self.items[item_id].name, alias)
        return list(out.values())[:limit]
