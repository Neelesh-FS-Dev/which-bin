"""Rules validator tests: the real Guildford file must pass, and each bad row must be rejected with a reason."""

from __future__ import annotations

import copy
import json
from datetime import date
from pathlib import Path

import pytest

from app.rules_validator import RulesValidator

ROOT = Path(__file__).resolve().parents[2]
TODAY = date(2026, 12, 4)


@pytest.fixture(scope="module")
def validator() -> RulesValidator:
    return RulesValidator.from_path(ROOT / "schemas" / "region-rules.schema.json")


@pytest.fixture(scope="module")
def item_ids() -> set[str]:
    raw = json.loads((ROOT / "data" / "items.json").read_text(encoding="utf-8"))
    return {i["id"] for i in raw["items"]}


@pytest.fixture
def guildford() -> dict:
    return json.loads((ROOT / "data" / "regions" / "guildford.json").read_text(encoding="utf-8"))


def _rule(**overrides: object) -> dict:
    row = {
        "item_id": "metal-can",
        "bin_category": "recycling",
        "preparation_steps": ["Empty it."],
        "basis": "explicit",
        "source_excerpt": "Empty tins, cans and cartons",
    }
    row.update(overrides)
    return row


def test_real_guildford_file_is_valid(validator: RulesValidator, item_ids: set[str], guildford: dict) -> None:
    report = validator.validate(guildford, known_item_ids=item_ids, today=TODAY)
    assert report.region_errors == []
    assert report.rejected == []
    assert report.ok
    assert len(report.accepted) == len(guildford["rules"])
    # Licence is unverified, so the validator must warn. Publication is blocked elsewhere.
    assert any("unverified" in w for w in report.warnings)


def test_bad_rows_are_rejected_and_good_rows_still_accepted(validator, item_ids, guildford):
    doc = copy.deepcopy(guildford)
    doc["rules"] = [
        _rule(),
        _rule(item_id="not-a-real-item"),
        _rule(item_id="glass-bottle-jar", bin_category="composting"),
        _rule(item_id="glass-bottle-jar", source_excerpt=""),
        _rule(item_id="foil-clean", preparation_steps=["x" * 300]),
        _rule(item_id="metal-can"),  # duplicate of row 0
        _rule(item_id="plastic-bottle-tub-tray", source_excerpt="Plastic\x07bottles"),
    ]
    report = validator.validate(doc, known_item_ids=item_ids, today=TODAY)
    assert [a["item_id"] for a in report.accepted] == ["metal-can"]
    rejected = {r.index: " | ".join(r.errors) for r in report.rejected}
    assert "not in the item catalogue" in rejected[1]
    assert "composting" in rejected[2]  # rejected by the schema enum before semantic checks
    assert "source_excerpt" in rejected[3] or "minLength" in rejected[3] or "shorter" in rejected[3]
    assert "preparation_steps" in rejected[4]
    assert "duplicate item_id" in rejected[5]
    assert "control characters" in rejected[6]
    assert not report.ok


def test_region_schema_error_is_reported(validator, item_ids, guildford):
    doc = copy.deepcopy(guildford)
    doc["region"]["postcode_districts"] = ["gu1"]  # lower case fails the pattern
    report = validator.validate(doc, known_item_ids=item_ids, today=TODAY)
    assert any("postcode_districts" in e for e in report.region_errors)
    assert not report.ok


def test_region_semantic_errors_are_reported(validator, item_ids, guildford):
    doc = copy.deepcopy(guildford)
    doc["region"]["source"]["url"] = "https://example.com/bins"  # host not allowed
    doc["region"]["source"]["retrieved_on"] = "2027-01-01"  # future date
    doc["bins"].append({**doc["bins"][0], "label": "Second green bin"})  # duplicate category, different label
    doc["bin_notes"] = {"compost": [{"text": "some text", "source_excerpt": "some text"}]}
    report = validator.validate(doc, known_item_ids=item_ids, today=TODAY)
    text = " | ".join(report.region_errors)
    assert "allowed_source_hosts" in text
    assert "future" in text
    assert "each bin category" in text
    assert "bin_notes/compost" in text
    assert not report.ok


def test_document_must_be_object(validator, item_ids):
    report = validator.validate([], known_item_ids=item_ids, today=TODAY)
    assert report.region_errors and not report.ok


def test_unknown_bin_category_in_bin_notes_is_rejected_even_with_good_rules(validator, item_ids, guildford):
    doc = copy.deepcopy(guildford)
    doc["rules"] = doc["rules"][:1]
    doc["bin_notes"]["compost"] = [{"text": "x" * 6, "source_excerpt": "x" * 6}]
    report = validator.validate(doc, known_item_ids=item_ids, today=TODAY)
    assert any("compost" in e for e in report.region_errors)


def test_schema_rejects_unknown_keys(validator, item_ids, guildford):
    doc = copy.deepcopy(guildford)
    doc["rules"][0]["price"] = 3
    report = validator.validate(doc, known_item_ids=item_ids, today=TODAY)
    assert (
        report.rejected
        and "price" in " ".join(report.rejected[0].errors)
        or any("price" in e for e in report.rejected[0].errors)
    )
