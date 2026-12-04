"""Response and request models. Shapes mirror openapi/contract.yaml; tests/test_contract.py checks them."""

from __future__ import annotations

import datetime as dt
import uuid
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class BinCategory(StrEnum):
    recycling = "recycling"
    general_waste = "general_waste"
    food_waste = "food_waste"
    garden_waste = "garden_waste"
    special_drop_off = "special_drop_off"
    not_accepted = "not_accepted"


class Confidence(StrEnum):
    high = "high"
    medium = "medium"
    low = "low"


class Problem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str
    title: str
    status: int
    detail: str | None = None
    request_id: str


class Health(BaseModel):
    status: Literal["ok", "degraded", "unavailable"]
    checks: dict[str, str] | None = None


class Source(BaseModel):
    name: str
    url: str
    source_type: Literal["official_council_dataset", "council_website", "national_guidance", "maintainer_check"]
    licence: str


class BinDefinition(BaseModel):
    category: BinCategory
    label: str
    icon: Literal["recycle", "trash", "leaf", "tree", "pin", "ban"]
    colour_name: str | None = None


class Note(BaseModel):
    text: str
    source_excerpt: str


class Region(BaseModel):
    id: str
    name: str
    country: Literal["GB"]
    postcode_districts: list[str]
    coverage_note: str | None = None
    bins: list[BinDefinition]
    bin_notes: dict[str, list[Note]]
    sources: list[Source]


class RegionList(BaseModel):
    regions: list[Region]


class RegionLookup(BaseModel):
    postcode_district: str
    regions: list[Region]


class ItemSummary(BaseModel):
    id: str
    name: str
    material: str


class RuleView(BaseModel):
    rule_id: str
    version: int = Field(ge=1)
    region_id: str
    item_id: str
    bin_category: BinCategory
    bin_label: str
    icon: str
    preparation_steps: list[str]
    basis: Literal["explicit", "implied"]
    notes: str | None = None
    source: Source
    source_excerpt: str
    verified_on: dt.date
    confidence: Confidence
    status: Literal["approved", "retired"]
    approved_at: dt.datetime | None = None


class UnknownNextStep(BaseModel):
    action: Literal["search_council_site", "contact_council", "report_item"]
    label: str
    url: str | None = None


class UnknownInfo(BaseModel):
    reason: Literal["no_item_match", "item_known_no_rule"]
    searched: str
    region_id: str | None = None
    next_steps: list[UnknownNextStep]


class MatchInfo(BaseModel):
    method: Literal["exact", "synonym", "ambiguous_alias", "fuzzy", "product_name"]
    score: float
    matched_alias: str | None = None


class SearchResult(BaseModel):
    item: ItemSummary
    match: MatchInfo
    rule: RuleView | None


class SearchGroup(BaseModel):
    bin_category: BinCategory
    label: str
    results: list[SearchResult]


class CacheInfo(BaseModel):
    hit: bool
    stored_at: dt.datetime | None = None


class SearchResponse(BaseModel):
    query: str
    region_id: str
    status: Literal["match", "candidates", "unknown"]
    groups: list[SearchGroup]
    candidates: list[SearchResult] = Field(max_length=5)
    unknown: UnknownInfo | None
    as_of: dt.datetime
    cache: CacheInfo


class ItemDetail(BaseModel):
    item: ItemSummary
    rule: RuleView | None
    unknown: UnknownInfo | None


class CatalogueItem(BaseModel):
    id: str
    name: str
    material: str
    aliases: list[str]


class RegionCatalogue(BaseModel):
    region_id: str
    rules_revision: int = Field(ge=0)
    generated_at: dt.datetime
    items: list[CatalogueItem]
    rules: list[RuleView]


class Suggestion(BaseModel):
    item_id: str
    name: str
    matched_alias: str


class AutocompleteResponse(BaseModel):
    suggestions: list[Suggestion]


class ProductInfo(BaseModel):
    name: str
    brand: str | None
    image_url: str | None
    fetched_at: dt.datetime


class ProductResponse(BaseModel):
    status: Literal["found", "ambiguous", "not_found"]
    barcode: str
    product: ProductInfo | None = None
    candidates: list[SearchResult] = Field(default_factory=list, max_length=5)
    result: SearchResult | None = None
    unknown: UnknownInfo | None = None
    attribution: Literal[
        "Product data from Open Food Facts (https://world.openfoodfacts.org), licensed under the ODbL."
    ] = "Product data from Open Food Facts (https://world.openfoodfacts.org), licensed under the ODbL."


class Challenge(BaseModel):
    challenge_id: str
    nonce: str
    difficulty_bits: int = Field(ge=12, le=24)
    expires_at: dt.datetime


class ReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["incorrect_result", "unknown_item", "other"]
    region_id: str = Field(min_length=2, max_length=40)
    query: str | None = Field(default=None, max_length=100)
    item_id: str | None = Field(default=None, max_length=80)
    rule_version_id: str | None = Field(default=None, max_length=200, description="rule_id:version")
    note: str | None = Field(default=None, max_length=500)
    challenge_id: str = Field(min_length=8, max_length=64)
    solution: str = Field(min_length=1, max_length=64)
    website: str | None = Field(default=None, description="Honeypot. Must be empty.")


class ReportReceipt(BaseModel):
    id: uuid.UUID
    status: Literal["received"] = "received"
    message: str = (
        "Thanks. We've received your report. We review reports regularly, "
        "but we can't promise a specific response time."
    )
