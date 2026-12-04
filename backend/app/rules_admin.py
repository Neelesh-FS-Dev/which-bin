"""Rules lifecycle: load items, import validated rows as pending_review, approve or reject versions, publish regions.

Every state change writes rule_audit. Approved versions are never edited; a change is a new version.
A second person must approve: approver must differ from the importer (docs/adr/0001-rules-storage.md).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db import Item, ItemAlias, Meta, Region, Rule, RuleAudit, RuleVersion
from app.normalise import normalise
from app.rules_validator import ValidationReport

CONFIDENCE_BY_SOURCE = {
    "official_council_dataset": "high",
    "council_website": "medium",
    "national_guidance": "medium",
    "maintainer_check": "low",
}
REVISION_KEY = "rules_revision"


class ReviewError(ValueError):
    """Raised when a review step is refused, for example self-approval or a wrong state."""


@dataclass
class ImportSummary:
    region_id: str
    new_versions: int = 0
    unchanged: int = 0
    rejected: int = 0


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def rules_revision(session: Session) -> int:
    value = session.scalar(select(Meta.value).where(Meta.key == REVISION_KEY))
    return int(value or 0)


def _bump_revision(session: Session) -> int:
    row = session.get(Meta, REVISION_KEY)
    if row is None:
        row = Meta(key=REVISION_KEY, value=0)
        session.add(row)
    row.value += 1
    session.flush()
    return row.value


def load_items(session: Session, items_doc: dict[str, Any]) -> int:
    """Upsert items and their aliases. Aliases are stored normalised; the matcher reads them directly."""
    count = 0
    for raw in items_doc["items"]:
        item = session.get(Item, raw["id"])
        if item is None:
            item = Item(id=raw["id"], name=raw["name"], material=raw["material"])
            session.add(item)
        else:
            item.name = raw["name"]
            item.material = raw["material"]
        session.execute(delete(ItemAlias).where(ItemAlias.item_id == raw["id"]))
        seen: set[str] = set()
        for alias_raw in (raw["name"], *raw["aliases"]):
            alias = normalise(alias_raw)
            if alias and alias not in seen:
                seen.add(alias)
                session.add(ItemAlias(alias_norm=alias, item_id=raw["id"]))
        count += 1
    session.flush()
    _bump_revision(session)
    return count


def _content_hash(row: dict[str, Any], source: dict[str, Any], verified_on: str) -> str:
    payload = {
        "item_id": row["item_id"],
        "bin_category": row["bin_category"],
        "preparation_steps": row["preparation_steps"],
        "basis": row["basis"],
        "notes": row.get("notes"),
        "source_excerpt": row["source_excerpt"],
        "verified_on": verified_on,
        "source": source,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _upsert_region(session: Session, doc: dict[str, Any]) -> Region:
    region_doc = doc["region"]
    source = region_doc["source"]
    region = session.get(Region, region_doc["id"])
    if region is None:
        region = Region(id=region_doc["id"], published=False)
        session.add(region)
    region.name = region_doc["name"]
    region.country = region_doc["country"]
    region.postcode_districts = list(region_doc["postcode_districts"])
    region.coverage_note = region_doc.get("coverage_note")
    region.allowed_source_hosts = list(region_doc["allowed_source_hosts"])
    region.bins = list(doc["bins"])
    region.bin_notes = dict(doc.get("bin_notes", {}))
    region.source_name = source["name"]
    region.source_url = source["url"]
    region.source_type = source["source_type"]
    region.licence = source["licence"]
    region.licence_note = source.get("licence_note")
    region.retrieved_on = dt.date.fromisoformat(source["retrieved_on"])
    session.flush()
    return region


def import_rules(session: Session, doc: dict[str, Any], report: ValidationReport, imported_by: str) -> ImportSummary:
    """Write accepted rows as pending_review versions. Rejected rows are not written.

    Unchanged rows (same content hash as the latest version) are skipped, so re-running an import is safe.
    """
    if report.region_errors:
        raise ReviewError("region-level errors: nothing imported")
    region = _upsert_region(session, doc)
    verified_on = doc["region"]["source"]["retrieved_on"]
    confidence = CONFIDENCE_BY_SOURCE[doc["region"]["source"]["source_type"]]
    bins_by_category = {b["category"]: b for b in doc["bins"]}
    summary = ImportSummary(region_id=region.id, rejected=len(report.rejected))
    now = _now()

    for row in report.accepted:
        rule_id = f"{region.id}:{row['item_id']}"
        rule = session.get(Rule, rule_id)
        if rule is None:
            rule = Rule(id=rule_id, region_id=region.id, item_id=row["item_id"], current_version=None)
            session.add(rule)
            session.flush()
        # Freeze source and bin label/icon in the snapshot so later region edits don't change this version.
        source = {
            **doc["region"]["source"],
            "bin_label": bins_by_category[row["bin_category"]]["label"],
            "bin_icon": bins_by_category[row["bin_category"]]["icon"],
        }
        digest = _content_hash(row, source, verified_on)
        latest = session.scalar(
            select(RuleVersion).where(RuleVersion.rule_id == rule_id).order_by(RuleVersion.version.desc()).limit(1)
        )
        if latest is not None and latest.content_hash == digest:
            summary.unchanged += 1
            continue
        next_version = (latest.version + 1) if latest else 1
        version = RuleVersion(
            rule_id=rule_id,
            version=next_version,
            status="pending_review",
            bin_category=row["bin_category"],
            preparation_steps=list(row["preparation_steps"]),
            basis=row["basis"],
            notes=row.get("notes"),
            source_excerpt=row["source_excerpt"],
            verified_on=dt.date.fromisoformat(verified_on),
            source_snapshot=source,
            confidence=confidence,
            content_hash=digest,
            imported_by=imported_by,
            imported_at=now,
        )
        session.add(version)
        session.flush()
        session.add(
            RuleAudit(
                rule_version_id=version.id,
                action="imported",
                actor=imported_by,
                at=now,
                detail={"basis": row["basis"], "bin_category": row["bin_category"]},
            )
        )
        summary.new_versions += 1
    session.flush()
    return summary


def _get_version(session: Session, rule_id: str, version: int) -> RuleVersion:
    row = session.scalar(select(RuleVersion).where(RuleVersion.rule_id == rule_id, RuleVersion.version == version))
    if row is None:
        raise ReviewError(f"no version {version} for {rule_id}")
    return row


def approve(session: Session, rule_id: str, version: int, approver: str) -> RuleVersion:
    approver = approver.strip()
    if not approver:
        raise ReviewError("approver is required")
    row = _get_version(session, rule_id, version)
    if row.status != "pending_review":
        raise ReviewError(f"{rule_id} v{version} is {row.status}, not pending_review")
    if row.imported_by == approver:
        raise ReviewError("the approver must differ from the importer (two-person review)")

    now = _now()
    rule = session.get(Rule, rule_id)
    assert rule is not None
    previous = session.scalar(
        select(RuleVersion).where(RuleVersion.rule_id == rule_id, RuleVersion.status == "approved")
    )
    if previous is not None:
        previous.status = "retired"
    row.status = "approved"
    row.approved_by = approver
    row.approved_at = now
    rule.current_version = version
    session.add(
        RuleAudit(
            rule_version_id=row.id,
            action="approved",
            actor=approver,
            at=now,
            detail={"replaces_version": previous.version if previous else None},
        )
    )
    session.flush()
    _bump_revision(session)
    return row


def reject(session: Session, rule_id: str, version: int, actor: str, reason: str) -> RuleVersion:
    row = _get_version(session, rule_id, version)
    if row.status != "pending_review":
        raise ReviewError(f"{rule_id} v{version} is {row.status}, not pending_review")
    row.status = "rejected"
    session.add(
        RuleAudit(
            rule_version_id=row.id,
            action="rejected",
            actor=actor.strip() or "unknown",
            at=_now(),
            detail={"reason": reason[:500]},
        )
    )
    session.flush()
    return row


def pending(session: Session, region_id: str) -> list[RuleVersion]:
    return list(
        session.scalars(
            select(RuleVersion)
            .join(Rule, Rule.id == RuleVersion.rule_id)
            .where(Rule.region_id == region_id, RuleVersion.status == "pending_review")
            .order_by(RuleVersion.rule_id, RuleVersion.version)
        )
    )


def set_published(session: Session, region_id: str, published: bool, *, accept_unverified_licence: bool) -> Region:
    region = session.get(Region, region_id)
    if region is None:
        raise ReviewError(f"unknown region {region_id}")
    if published and region.licence == "unverified" and not accept_unverified_licence:
        raise ReviewError(
            "refusing to publish: source licence is unverified (see docs/licensing.md). "
            "Pass accept_unverified_licence only for development."
        )
    region.published = published
    session.flush()
    _bump_revision(session)
    return region


def approved_count(session: Session, region_id: str) -> int:
    return int(
        session.scalar(
            select(func.count()).select_from(Rule).where(Rule.region_id == region_id, Rule.current_version.is_not(None))
        )
        or 0
    )
