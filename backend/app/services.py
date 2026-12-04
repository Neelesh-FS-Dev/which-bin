"""Application services: search, autocomplete, items, rule versions, barcode lookup, reports.

Routes call these functions. They take a SQLAlchemy session and a Redis client, and return plain dicts that the
Pydantic models validate.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import logging
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx
import redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import infra
from app.config import Settings
from app.db import Item, ItemAlias, Product, Region, ReportFlag, Rule, RuleVersion
from app.matching import Index, ItemRecord, MatchResult
from app.normalise import normalise
from app.observability import (
    BARCODE_TOTAL,
    PROVIDER_LATENCY,
    REPORT_TOTAL,
    SEARCH_LATENCY,
    SEARCH_TOTAL,
    UNKNOWN_TOTAL,
    span,
)
from app.rules_admin import rules_revision

log = logging.getLogger("app.services")
UTC = dt.UTC


class ApiError(Exception):
    def __init__(self, status: int, slug: str, title: str, detail: str | None = None) -> None:
        super().__init__(title)
        self.status = status
        self.slug = slug
        self.title = title
        self.detail = detail


def _utcnow() -> dt.datetime:
    return dt.datetime.now(UTC)


def _iso(value: dt.datetime) -> str:
    return value.isoformat()


# --- catalogue: in-process index, rebuilt when rules_revision changes -----------------------------


@dataclass(frozen=True)
class RegionInfo:
    """The fields search needs from a published region. Plain values, so they outlive the session."""

    id: str
    name: str
    source_url: str
    bins: tuple[dict[str, Any], ...]


class Catalogue:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rev = -1
        self.index: Index = Index([])
        self.regions: dict[str, RegionInfo] = {}
        self.item_names: dict[str, str] = {}
        self.item_materials: dict[str, str] = {}
        self._region_rules: dict[str, dict[str, dict[str, Any]]] = {}

    def ensure(self, session: Session, rev: int) -> None:
        with self._lock:
            if rev == self._rev:
                return
            items = list(session.scalars(select(Item)))
            aliases = session.execute(select(ItemAlias.item_id, ItemAlias.alias_norm)).all()
            by_item: dict[str, list[str]] = {}
            for item_id, alias in aliases:
                by_item.setdefault(item_id, []).append(alias)
            self.index = Index(ItemRecord(i.id, i.name, tuple(by_item.get(i.id, []))) for i in items)
            self.item_names = {i.id: i.name for i in items}
            self.item_materials = {i.id: i.material for i in items}
            self.regions = {
                r.id: RegionInfo(r.id, r.name, r.source_url, tuple(r.bins))
                for r in session.scalars(select(Region).where(Region.published.is_(True)))
            }
            self._region_rules = {}
            self._rev = rev

    def rules_for(self, session: Session, region_id: str) -> dict[str, dict[str, Any]]:
        """Approved rule views for a region, keyed by item id. Built from the current revision only."""
        with self._lock:
            cached = self._region_rules.get(region_id)
        if cached is not None:
            return cached
        rows = session.execute(
            select(RuleVersion, Rule)
            .join(Rule, Rule.id == RuleVersion.rule_id)
            .where(
                Rule.region_id == region_id,
                Rule.current_version == RuleVersion.version,
                RuleVersion.status == "approved",
            )
        ).all()
        views = {rule.item_id: rule_view(rv, rule) for rv, rule in rows}
        with self._lock:
            self._region_rules[region_id] = views
        return views


CATALOGUE = Catalogue()


def rule_view(rv: RuleVersion, rule: Rule) -> dict[str, Any]:
    snap = rv.source_snapshot
    return {
        "rule_id": rule.id,
        "version": rv.version,
        "region_id": rule.region_id,
        "item_id": rule.item_id,
        "bin_category": rv.bin_category,
        "bin_label": snap["bin_label"],
        "icon": snap["bin_icon"],
        "preparation_steps": list(rv.preparation_steps),
        "basis": rv.basis,
        "notes": rv.notes,
        "source": {
            "name": snap["name"],
            "url": snap["url"],
            "source_type": snap["source_type"],
            "licence": snap["licence"],
        },
        "source_excerpt": rv.source_excerpt,
        "verified_on": rv.verified_on.isoformat(),
        "confidence": rv.confidence,
        "status": rv.status,
        "approved_at": rv.approved_at.isoformat() if rv.approved_at else None,
    }


def resolve(session: Session, region_id: str) -> tuple[RegionInfo, int]:
    """Return the published region and the current rules revision. One DB read on the hot path, then memory."""
    rev = rules_revision(session)
    CATALOGUE.ensure(session, rev)
    region = CATALOGUE.regions.get(region_id)
    if region is None:
        raise ApiError(
            404, "no-coverage", "No coverage for this region", f"No published rules for region '{region_id}'."
        )
    return region, rev


def _unknown(reason: str, searched: str, region: RegionInfo | None) -> dict[str, Any]:
    steps: list[dict[str, Any]] = []
    if region is not None:
        steps.append(
            {
                "action": "search_council_site",
                "label": f"Check {region.name}'s bin guide",
                "url": region.source_url,
            }
        )
        steps.append({"action": "contact_council", "label": f"Contact {region.name}", "url": None})
    steps.append({"action": "report_item", "label": "Report this item", "url": None})
    return {
        "reason": reason,
        "searched": searched,
        "region_id": region.id if region else None,
        "next_steps": steps,
    }


def _result(item_id: str, names: dict[str, str], match: Any, rules: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {
        "item": {"id": item_id, "name": names[item_id], "material": ""},
        "match": {"method": match.method, "score": match.score, "matched_alias": match.matched_alias},
        "rule": rules.get(item_id),
    }


def _material_fill(result: dict[str, Any], materials: dict[str, str]) -> dict[str, Any]:
    result["item"]["material"] = materials.get(result["item"]["id"], "")
    return result


def _search_payload(
    outcome: MatchResult,
    query: str,
    region: RegionInfo,
    cat: Catalogue,
    rules: dict[str, dict[str, Any]],
    limit: int,
) -> dict[str, Any]:
    names, mats = cat.item_names, cat.item_materials

    if outcome.status == "match" and outcome.item_id is not None:
        match = outcome.candidates[0]
        item_id = outcome.item_id
        result = _material_fill(_result(item_id, names, match, rules), mats)
        if result["rule"] is None:
            UNKNOWN_TOTAL.labels(reason="item_known_no_rule").inc()
            return {
                "query": query,
                "region_id": region.id,
                "status": "unknown",
                "groups": [],
                "candidates": [],
                "unknown": _unknown("item_known_no_rule", query, region),
            }
        bin_def = next(b for b in region.bins if b["category"] == result["rule"]["bin_category"])
        group = {"bin_category": bin_def["category"], "label": bin_def["label"], "results": [result][:limit]}
        return {
            "query": query,
            "region_id": region.id,
            "status": "match",
            "groups": [group],
            "candidates": [],
            "unknown": None,
        }

    if outcome.status == "candidates":
        cands = [_material_fill(_result(c.item_id, names, c, rules), mats) for c in outcome.candidates]
        return {
            "query": query,
            "region_id": region.id,
            "status": "candidates",
            "groups": [],
            "candidates": cands[: min(limit, 5)],
            "unknown": None,
        }

    UNKNOWN_TOTAL.labels(reason="no_item_match").inc()
    return {
        "query": query,
        "region_id": region.id,
        "status": "unknown",
        "groups": [],
        "candidates": [],
        "unknown": _unknown("no_item_match", query, region),
    }


def search(session: Session, r: redis.Redis, settings: Settings, region_id: str, q: str, limit: int) -> dict[str, Any]:
    started = time.perf_counter()
    query = q.strip()
    if not normalise(query):
        raise ApiError(400, "invalid-query", "Query is empty", "Enter an item name, for example 'tin' or 'foil'.")
    region, rev = resolve(session, region_id)
    key = f"search:{region_id}:{rev}:{normalise(query)}:{limit}"

    cached = infra.cache_get(r, key)
    if cached is not None:
        cached["cache"] = {"hit": True, "stored_at": cached["as_of"]}
        SEARCH_TOTAL.labels(outcome=cached["status"], cached="true").inc()
        SEARCH_LATENCY.labels(cached="true").observe(time.perf_counter() - started)
        return cached

    with span("search.match", region_id=region_id):
        rules = CATALOGUE.rules_for(session, region_id)
        outcome = CATALOGUE.index.match(query)
        payload = _search_payload(outcome, query, region, CATALOGUE, rules, limit)
    now = _utcnow()
    payload["as_of"] = _iso(now)
    payload["cache"] = {"hit": False, "stored_at": None}
    to_store = {**payload, "cache": {"hit": True, "stored_at": None}}
    infra.cache_set(r, key, to_store, settings.search_cache_ttl_s)
    SEARCH_TOTAL.labels(outcome=payload["status"], cached="false").inc()
    SEARCH_LATENCY.labels(cached="false").observe(time.perf_counter() - started)
    return payload


def autocomplete(session: Session, region_id: str, q: str, limit: int) -> dict[str, Any]:
    region_check, rev = resolve(session, region_id)
    rules = CATALOGUE.rules_for(session, region_check.id)
    suggestions = CATALOGUE.index.autocomplete(q, set(rules), limit)
    return {
        "suggestions": [{"item_id": s.item_id, "name": s.name, "matched_alias": s.matched_alias} for s in suggestions]
    }


def get_item(session: Session, item_id: str, region_id: str) -> dict[str, Any]:
    region, rev = resolve(session, region_id)
    if item_id not in CATALOGUE.item_names:
        raise ApiError(404, "not-found", "Item not found", f"No item '{item_id}'.")
    item = {
        "id": item_id,
        "name": CATALOGUE.item_names[item_id],
        "material": CATALOGUE.item_materials[item_id],
    }
    rule = CATALOGUE.rules_for(session, region.id).get(item_id)
    if rule is None:
        return {"item": item, "rule": None, "unknown": _unknown("item_known_no_rule", item["name"], region)}
    return {"item": item, "rule": rule, "unknown": None}


def get_catalogue(session: Session, region_id: str) -> dict[str, Any]:
    """Everything the app needs to answer offline for one region: items with aliases, and approved rules."""
    region, rev = resolve(session, region_id)
    rules = CATALOGUE.rules_for(session, region.id)
    items = [
        {
            "id": item_id,
            "name": CATALOGUE.item_names[item_id],
            "material": CATALOGUE.item_materials[item_id],
            "aliases": CATALOGUE.index.aliases_for(item_id),
        }
        for item_id in sorted(rules)
    ]
    return {
        "region_id": region.id,
        "rules_revision": rev,
        "generated_at": _iso(_utcnow()),
        "items": items,
        "rules": [rules[i] for i in sorted(rules)],
    }


def get_rule_version(session: Session, rule_id: str, version: int) -> dict[str, Any]:
    row = session.scalar(select(RuleVersion).where(RuleVersion.rule_id == rule_id, RuleVersion.version == version))
    if row is None or row.status not in ("approved", "retired"):
        raise ApiError(404, "not-found", "Rule version not found", f"No approved version {version} of {rule_id}.")
    rule = session.get(Rule, rule_id)
    assert rule is not None
    return rule_view(row, rule)


# --- product lookup (Open Food Facts) ------------------------------------------------------------


def valid_gtin(code: str) -> bool:
    if not code.isdigit() or len(code) not in (8, 12, 13, 14):
        return False
    digits = [int(c) for c in code]
    body, check = digits[:-1], digits[-1]
    total = sum(d * (3 if (len(body) - i) % 2 == 1 else 1) for i, d in enumerate(body))
    return (10 - total % 10) % 10 == check


def _fetch_off(settings: Settings, barcode: str) -> dict[str, Any] | None:
    """Return the product dict, or None when Open Food Facts does not have it. Raises ApiError when unavailable."""
    url = f"{settings.off_base_url.rstrip('/')}/api/v2/product/{barcode}.json"
    params = {"fields": "code,status,product_name,product_name_en,brands,categories,image_front_small_url"}
    headers = {
        "User-Agent": f"WhichBin/0.1 (contact: {settings.off_contact or 'unset'})",
        "Accept": "application/json",
    }
    started = time.perf_counter()
    status_label = "error"
    try:
        with span("provider.open_food_facts", barcode_len=len(barcode)):
            resp = httpx.get(url, params=params, headers=headers, timeout=settings.off_timeout_s)
        status_label = str(resp.status_code)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        body = resp.json()
    except (httpx.HTTPError, ValueError):
        log.warning("open food facts request failed", extra={"barcode_len": len(barcode)}, exc_info=True)
        raise ApiError(
            503,
            "provider-unavailable",
            "Product lookup is unavailable right now",
            "Try again later or search by item name.",
        ) from None
    finally:
        PROVIDER_LATENCY.labels(status=status_label).observe(time.perf_counter() - started)
    if body.get("status") != 1 or not isinstance(body.get("product"), dict):
        return None
    product: dict[str, Any] = body["product"]
    return product


def lookup_product(session: Session, settings: Settings, region_id: str, barcode: str) -> dict[str, Any]:
    if not valid_gtin(barcode):
        raise ApiError(
            400,
            "invalid-barcode",
            "Barcode is not valid",
            "Check the digits and try again, or search by name.",
        )
    region, rev = resolve(session, region_id)
    now = _utcnow()

    row = session.get(Product, barcode)
    ttl = settings.product_found_ttl_s if row and row.status == "found" else settings.product_not_found_ttl_s
    fresh = row is not None and (now - row.fetched_at).total_seconds() < ttl
    if not fresh:
        off = _fetch_off(settings, barcode)
        if row is None:
            row = Product(barcode=barcode, status="not_found", fetched_at=now)
            session.add(row)
        row.status = "found" if off else "not_found"
        row.name = (off or {}).get("product_name") or (off or {}).get("product_name_en") or None
        row.brand = (off or {}).get("brands") or None
        row.image_url = (off or {}).get("image_front_small_url") or None
        row.categories = (off or {}).get("categories") or None
        row.fetched_at = now
        session.flush()
    assert row is not None

    if row.status != "found":
        BARCODE_TOTAL.labels(outcome="not_found").inc()
        return {
            "status": "not_found",
            "barcode": barcode,
            "product": None,
            "candidates": [],
            "result": None,
            "unknown": None,
        }

    product = {
        "name": row.name or "",
        "brand": row.brand,
        "image_url": row.image_url,
        "fetched_at": _iso(row.fetched_at),
    }
    if not row.name:
        BARCODE_TOTAL.labels(outcome="no_name").inc()
        return {
            "status": "found",
            "barcode": barcode,
            "product": product,
            "candidates": [],
            "result": None,
            "unknown": _unknown("no_item_match", barcode, region),
        }

    rules = CATALOGUE.rules_for(session, region.id)
    outcome = CATALOGUE.index.map_product_name(row.name)
    if outcome.status == "match" and outcome.item_id is not None:
        result = _material_fill(
            _result(outcome.item_id, CATALOGUE.item_names, outcome.candidates[0], rules),
            CATALOGUE.item_materials,
        )
        if result["rule"] is None:
            BARCODE_TOTAL.labels(outcome="matched_no_rule").inc()
            return {
                "status": "found",
                "barcode": barcode,
                "product": product,
                "candidates": [],
                "result": result,
                "unknown": _unknown("item_known_no_rule", row.name, region),
            }
        BARCODE_TOTAL.labels(outcome="match").inc()
        return {
            "status": "found",
            "barcode": barcode,
            "product": product,
            "candidates": [],
            "result": result,
            "unknown": None,
        }
    if outcome.status == "candidates":
        BARCODE_TOTAL.labels(outcome="ambiguous").inc()
        cands = [
            _material_fill(_result(c.item_id, CATALOGUE.item_names, c, rules), CATALOGUE.item_materials)
            for c in outcome.candidates
        ]
        return {
            "status": "ambiguous",
            "barcode": barcode,
            "product": product,
            "candidates": cands,
            "result": None,
            "unknown": None,
        }
    BARCODE_TOTAL.labels(outcome="no_mapping").inc()
    return {
        "status": "found",
        "barcode": barcode,
        "product": product,
        "candidates": [],
        "result": None,
        "unknown": _unknown("no_item_match", row.name, region),
    }


# --- reports --------------------------------------------------------------------------------------


def device_hash(secret: str, device_id: str) -> str:
    return hmac.new(secret.encode(), device_id.encode(), hashlib.sha256).hexdigest()


def create_report(
    session: Session, r: redis.Redis, settings: Settings, body: dict[str, Any], device_id: str, client_ip: str
) -> dict[str, Any]:
    if body.get("website"):
        raise ApiError(403, "bot-check-failed", "Report not accepted")

    for key, limit, window in (
        (f"rl:report:dev:{device_id}", settings.rl_report_device_hour, 3600),
        (f"rl:report:ip:{client_ip}", settings.rl_report_ip_hour, 3600),
    ):
        decision = infra.rate_limit(r, key, limit, window)
        if not decision.allowed:
            raise ApiError(429, "rate-limited", "Too many reports", f"Try again in {decision.retry_after_s}s.")

    challenge = infra.consume_challenge(r, body["challenge_id"])
    if challenge is None or not infra.verify_pow(challenge["nonce"], body["solution"], challenge["bits"]):
        raise ApiError(403, "bot-check-failed", "Report not accepted", "Please try the form again.")

    region = session.get(Region, body["region_id"])
    if region is None:
        raise ApiError(400, "invalid-region", "Unknown region")
    if body.get("item_id") and session.get(Item, body["item_id"]) is None:
        raise ApiError(400, "invalid-item", "Unknown item")
    rule_id: str | None = None
    rule_version: int | None = None
    if body.get("rule_version_id"):
        rule_id, _, version_s = str(body["rule_version_id"]).rpartition(":")
        if not rule_id or not version_s.isdigit() or session.get(Rule, rule_id) is None:
            raise ApiError(400, "invalid-rule-version", "Unknown rule version")
        rule_version = int(version_s)

    flag = ReportFlag(
        id=uuid.uuid4(),
        kind=body["kind"],
        status="open",
        region_id=region.id,
        query=(body.get("query") or None) and body["query"][:100],
        item_id=body.get("item_id") or None,
        rule_id=rule_id,
        rule_version=rule_version,
        note=(body.get("note") or None) and body["note"][:500],
        device_hash=device_hash(settings.device_hash_secret.get_secret_value(), device_id),
        created_at=_utcnow(),
    )
    session.add(flag)
    session.flush()
    REPORT_TOTAL.labels(kind=flag.kind).inc()
    return {"id": flag.id, "status": "received"}
