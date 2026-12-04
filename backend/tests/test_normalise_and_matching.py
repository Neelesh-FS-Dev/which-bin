"""Matching and synonym tests. The item catalogue is the real data/items.json, so these tests fail if the data
drifts in a way that breaks the documented behaviour (see docs/matching.md)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.matching import Index, ItemRecord
from app.normalise import normalise, singularise

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def index() -> Index:
    raw = json.loads((ROOT / "data" / "items.json").read_text(encoding="utf-8"))
    return Index(ItemRecord(i["id"], i["name"], tuple(i["aliases"])) for i in raw["items"])


# --- normalise ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Tins", "tin"),
        ("  Crisp   PACKETS!! ", "crisp packet"),
        ("What bin do I put a tin in?", "tin"),
        ("batteries", "battery"),
        ("nappies", "nappy"),
        ("glasses", "glass"),
        ("glass", "glass"),
        ("Café", "cafe"),
        ("e-cig", "e cig"),
        ("", ""),
        ("the bin", ""),
    ],
)
def test_normalise(raw: str, expected: str) -> None:
    assert normalise(raw) == expected


@pytest.mark.parametrize(
    ("token", "expected"), [("gas", "gas"), ("bus", "bus"), ("boxes", "box"), ("peaches", "peach")]
)
def test_singularise_edge_cases(token: str, expected: str) -> None:
    assert singularise(token) == expected


# --- exact, synonym and plural matches --------------------------------------


@pytest.mark.parametrize(
    ("query", "item_id"),
    [
        ("tin", "metal-can"),
        ("can", "metal-can"),
        ("tins", "metal-can"),
        ("soda cans", "metal-can"),
        ("Milk carton", "metal-can"),
        ("carrier bags", "plastic-carrier-bag"),
        ("paint tin", "paint-tin"),
        ("paint", "paint-tin"),
        ("yogurt pot", "plastic-bottle-tub-tray"),
        ("yogurt", "dairy-food"),
        ("wine glass", "drinking-glass-crockery"),
        ("crisp packet", "crisp-packet-sweet-wrapper"),
        ("clothes", "textiles-nappies"),
        ("nappy", "textiles-nappies"),
        ("batteries", "battery"),
        ("vapes", "vape"),
        ("black bin bags", "black-bin-bag"),
        ("fish", "meat-fish-bones"),
        ("tea bags", "tea-bags-grounds"),
    ],
)
def test_unambiguous_alias_is_a_match(index: Index, query: str, item_id: str) -> None:
    result = index.match(query)
    assert result.status == "match", result
    assert result.item_id == item_id
    assert result.candidates[0].method in {"exact", "synonym"}


# --- ambiguity: never pick between items --------------------------------------


@pytest.mark.parametrize(
    ("query", "expected_ids"),
    [
        ("foil", {"foil-clean", "crisp-packet-sweet-wrapper"}),
        ("bottle", {"glass-bottle-jar", "plastic-bottle-tub-tray"}),
        ("bag", {"plastic-carrier-bag", "black-bin-bag"}),
        ("glass", {"glass-bottle-jar", "drinking-glass-crockery"}),
    ],
)
def test_ambiguous_alias_returns_candidates(index: Index, query: str, expected_ids: set[str]) -> None:
    result = index.match(query)
    assert result.status == "candidates", result
    assert result.item_id is None
    assert {c.item_id for c in result.candidates} == expected_ids
    assert all(c.method == "ambiguous_alias" for c in result.candidates)


def test_foil_candidates_show_both_bins_not_one(index: Index) -> None:
    result = index.match("Foil")
    bins = {c.item_id for c in result.candidates}
    assert "foil-clean" in bins and "crisp-packet-sweet-wrapper" in bins


# --- typos: fuzzy only ever gives candidates ----------------------------------


@pytest.mark.parametrize(
    ("query", "top_item"), [("alumium foil", "foil-clean"), ("batery", "battery"), ("tinz", "metal-can")]
)
def test_typos_return_candidates_never_a_match(index: Index, query: str, top_item: str) -> None:
    result = index.match(query)
    assert result.status == "candidates", result
    assert result.candidates[0].item_id == top_item
    assert result.candidates[0].method == "fuzzy"


@pytest.mark.parametrize("query", ["wrapper", "sweet", "packet"])
def test_vague_words_never_auto_match(index: Index, query: str) -> None:
    # "wrapper" could be a sweet wrapper, a crisp packet or a cling-film wrap. Never a single guess.
    assert index.match(query).status != "match"


# --- unknown and brand-like inputs -------------------------------------------


@pytest.mark.parametrize("query", ["xyzzy", "Pringles tube", "qwerty plonk", "bin", "the"])
def test_no_candidate_is_unknown(index: Index, query: str) -> None:
    result = index.match(query)
    assert result.status != "match", result
    if result.status == "unknown":
        assert result.candidates == ()


def test_empty_query_is_unknown(index: Index) -> None:
    assert index.match("   ").status == "unknown"


def test_cooking_oil_matches_item_without_rule(index: Index) -> None:
    # Matching only knows items. Whether a rule exists is the service's job.
    result = index.match("cooking oil")
    assert result.status == "match" and result.item_id == "cooking-oil"


# --- product name mapping (containment, never fuzzy) --------------------------


@pytest.mark.parametrize(
    ("product_name", "item_id"),
    [
        ("Heinz Baked Beans 400g", "rice-pasta-beans"),
        ("Coca-Cola Soda Can 330ml", "metal-can"),
        ("Plastic Bottle Water 1L", "plastic-bottle-tub-tray"),
        ("Brand X Carrier Bags Pack", "plastic-carrier-bag"),
    ],
)
def test_product_name_mapping_one_item(index: Index, product_name: str, item_id: str) -> None:
    result = index.map_product_name(product_name)
    assert result.status == "match", result
    assert result.item_id == item_id
    assert result.candidates[0].method == "product_name"


def test_product_name_with_two_items_is_candidates(index: Index) -> None:
    result = index.map_product_name("Clean Foil Wrap")
    assert result.status == "candidates"
    assert {c.item_id for c in result.candidates} == {"foil-clean", "crisp-packet-sweet-wrapper"}


def test_product_name_no_alias_is_unknown(index: Index) -> None:
    assert index.map_product_name("Mystery Sauce 250ml").status == "unknown"


# --- autocomplete --------------------------------------------------------------


def test_autocomplete_prefers_prefix_and_respects_allowed_set(index: Index) -> None:
    allowed = {"metal-can", "aerosol-can", "battery"}
    suggestions = index.autocomplete("ca", allowed, limit=8)
    ids = [s.item_id for s in suggestions]
    assert "metal-can" in ids and "aerosol-can" in ids
    assert "battery" not in ids  # does not match "ca" and is allowed, but not a prefix match
    assert all(s.item_id in allowed for s in suggestions)


def test_autocomplete_limit_and_empty(index: Index) -> None:
    assert index.autocomplete("", {"metal-can"}, 8) == []
    assert len(index.autocomplete("t", set(index.items), limit=3)) <= 3
