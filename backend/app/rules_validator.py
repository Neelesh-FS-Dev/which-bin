"""Validation for council rules files. Rows that fail are rejected and reported; good rows are returned.

Two layers: JSON Schema (structure, lengths, patterns) and semantic checks (known items, bin categories,
duplicates, source host, future dates, control characters). Nothing here writes to the database.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from jsonschema import Draft202012Validator

CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass
class RowResult:
    index: int
    item_id: str | None
    errors: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {"index": self.index, "item_id": self.item_id, "errors": self.errors}


@dataclass
class ValidationReport:
    region_id: str | None = None
    region_errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    accepted: list[dict[str, Any]] = field(default_factory=list)
    rejected: list[RowResult] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.region_errors and not self.rejected

    def to_dict(self) -> dict[str, Any]:
        return {
            "region_id": self.region_id,
            "ok": self.ok,
            "region_errors": self.region_errors,
            "warnings": self.warnings,
            "accepted_rows": len(self.accepted),
            "rejected_rows": [r.to_dict() for r in self.rejected],
        }


def _path(err: Any) -> str:
    return "/".join(str(p) for p in err.absolute_path) or "(root)"


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


class RulesValidator:
    def __init__(self, schema: dict[str, Any]) -> None:
        self._schema = schema
        region_required = [r for r in schema["required"] if r != "rules"]
        self._region_validator = Draft202012Validator({**schema, "required": region_required})
        self._rule_validator = Draft202012Validator({"$defs": schema["$defs"], "$ref": "#/$defs/rule"})

    @classmethod
    def from_path(cls, path: Path) -> RulesValidator:
        return cls(json.loads(path.read_text(encoding="utf-8")))

    def validate(self, doc: Any, *, known_item_ids: set[str], today: date) -> ValidationReport:
        report = ValidationReport()
        if not isinstance(doc, dict):
            report.region_errors.append("(root): document must be a JSON object")
            return report

        region_doc = {k: v for k, v in doc.items() if k != "rules"}
        report.region_errors.extend(f"{_path(e)}: {e.message}" for e in self._region_validator.iter_errors(region_doc))
        region_raw = doc.get("region")
        region: dict[str, Any] = region_raw if isinstance(region_raw, dict) else {}
        report.region_id = region.get("id")
        if not report.region_errors:
            self._region_semantics(doc, report, today)

        rules = doc.get("rules", [])
        if not isinstance(rules, list):
            report.region_errors.append("rules: must be an array")
            return report

        bin_categories = {b.get("category") for b in doc.get("bins", []) if isinstance(b, dict)}
        seen: set[str] = set()
        for index, row in enumerate(rules):
            item_id = row.get("item_id") if isinstance(row, dict) else None
            errors = [f"{_path(e)}: {e.message}" for e in self._rule_validator.iter_errors(row)]
            if not errors:
                if row["item_id"] not in known_item_ids:
                    errors.append(f"item_id '{row['item_id']}' is not in the item catalogue")
                if row["bin_category"] not in bin_categories:
                    errors.append(f"bin_category '{row['bin_category']}' is not defined for this region")
                if row["item_id"] in seen:
                    errors.append("duplicate item_id: only the first row for an item is accepted")
            if any(CONTROL_CHARS.search(s) for s in _strings(row)):
                errors.append("control characters are not allowed")
            if errors:
                report.rejected.append(RowResult(index, item_id, errors))
            else:
                report.accepted.append(row)
                seen.add(row["item_id"])
        return report

    def _region_semantics(self, doc: dict[str, Any], report: ValidationReport, today: date) -> None:
        region = doc["region"]
        source = region["source"]
        if date.fromisoformat(source["retrieved_on"]) > today:
            report.region_errors.append("region.source.retrieved_on: date is in the future")
        host = urlparse(source["url"]).hostname or ""
        if host not in region["allowed_source_hosts"]:
            report.region_errors.append(f"region.source.url: host '{host}' is not in allowed_source_hosts")
        if source["licence"] == "unverified":
            report.warnings.append(
                "source licence is unverified: the region can be loaded for development but cannot be published"
            )

        categories = [b["category"] for b in doc["bins"]]
        if len(categories) != len(set(categories)):
            report.region_errors.append("bins: each bin category may appear only once")
        for key in doc.get("bin_notes", {}):
            if key not in categories:
                report.region_errors.append(f"bin_notes/{key}: no bin of that category is defined")
        if any(CONTROL_CHARS.search(s) for s in _strings(doc.get("bin_notes", {}))):
            report.region_errors.append("bin_notes: control characters are not allowed")
