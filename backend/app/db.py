from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    create_engine,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

BIN_CATEGORIES = (
    "recycling",
    "general_waste",
    "food_waste",
    "garden_waste",
    "special_drop_off",
    "not_accepted",
)
RULE_STATUSES = ("pending_review", "approved", "rejected", "retired")
CONFIDENCE_LEVELS = ("high", "medium", "low")
SOURCE_TYPES = ("official_council_dataset", "council_website", "national_guidance", "maintainer_check")
REPORT_KINDS = ("incorrect_result", "unknown_item", "other")
REPORT_STATUSES = ("open", "triaged", "accepted", "rejected", "duplicate")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


class Base(DeclarativeBase):
    pass


class Region(Base):
    __tablename__ = "regions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    country: Mapped[str] = mapped_column(String(2))
    postcode_districts: Mapped[list[str]] = mapped_column(ARRAY(String(5)))
    coverage_note: Mapped[str | None] = mapped_column(Text, default=None)
    allowed_source_hosts: Mapped[list[str]] = mapped_column(ARRAY(String(253)))
    bins: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    bin_notes: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    source_name: Mapped[str] = mapped_column(String(200))
    source_url: Mapped[str] = mapped_column(Text)
    source_type: Mapped[str] = mapped_column(String(40))
    licence: Mapped[str] = mapped_column(String(120))
    licence_note: Mapped[str | None] = mapped_column(Text, default=None)
    retrieved_on: Mapped[dt.date] = mapped_column(Date)
    published: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (CheckConstraint(f"source_type IN ({_in(SOURCE_TYPES)})", name="ck_regions_source_type"),)


class Item(Base):
    __tablename__ = "items"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    material: Mapped[str] = mapped_column(String(40))
    aliases: Mapped[list[ItemAlias]] = relationship(back_populates="item", cascade="all, delete-orphan")


class ItemAlias(Base):
    __tablename__ = "item_aliases"

    alias_norm: Mapped[str] = mapped_column(String(200), primary_key=True)
    item_id: Mapped[str] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), primary_key=True)
    item: Mapped[Item] = relationship(back_populates="aliases")


class Rule(Base):
    __tablename__ = "rules"

    id: Mapped[str] = mapped_column(String(160), primary_key=True)  # "{region_id}:{item_id}"
    region_id: Mapped[str] = mapped_column(ForeignKey("regions.id"))
    item_id: Mapped[str] = mapped_column(ForeignKey("items.id"))
    current_version: Mapped[int | None] = mapped_column(Integer, default=None)

    __table_args__ = (UniqueConstraint("region_id", "item_id", name="uq_rules_region_item"),)


class RuleVersion(Base):
    __tablename__ = "rule_versions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    rule_id: Mapped[str] = mapped_column(ForeignKey("rules.id"))
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20))
    bin_category: Mapped[str] = mapped_column(String(30))
    preparation_steps: Mapped[list[str]] = mapped_column(JSONB, default=list)
    basis: Mapped[str] = mapped_column(String(10))
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    source_excerpt: Mapped[str] = mapped_column(Text)
    verified_on: Mapped[dt.date] = mapped_column(Date)
    source_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    confidence: Mapped[str] = mapped_column(String(10))
    content_hash: Mapped[str] = mapped_column(String(64))
    imported_by: Mapped[str] = mapped_column(String(120))
    imported_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[str | None] = mapped_column(String(120), default=None)
    approved_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    __table_args__ = (
        UniqueConstraint("rule_id", "version", name="uq_rule_versions_rule_version"),
        CheckConstraint(f"status IN ({_in(RULE_STATUSES)})", name="ck_rule_versions_status"),
        CheckConstraint(f"bin_category IN ({_in(BIN_CATEGORIES)})", name="ck_rule_versions_bin"),
        CheckConstraint(f"confidence IN ({_in(CONFIDENCE_LEVELS)})", name="ck_rule_versions_confidence"),
        CheckConstraint(
            "status NOT IN ('approved', 'retired') OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)",
            name="ck_rule_versions_approval_recorded",
        ),
    )


class RuleAudit(Base):
    __tablename__ = "rule_audit"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    rule_version_id: Mapped[int] = mapped_column(ForeignKey("rule_versions.id"))
    action: Mapped[str] = mapped_column(String(20))
    actor: Mapped[str] = mapped_column(String(120))
    at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class Meta(Base):
    """Single-row counters. rules_revision changes on every approval, which invalidates caches."""

    __tablename__ = "meta"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[int] = mapped_column(BigInteger)


class Product(Base):
    __tablename__ = "products"

    barcode: Mapped[str] = mapped_column(String(14), primary_key=True)
    status: Mapped[str] = mapped_column(String(20))
    name: Mapped[str | None] = mapped_column(Text, default=None)
    brand: Mapped[str | None] = mapped_column(Text, default=None)
    image_url: Mapped[str | None] = mapped_column(Text, default=None)
    categories: Mapped[str | None] = mapped_column(Text, default=None)
    source: Mapped[str] = mapped_column(String(40), default="open_food_facts")
    fetched_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (CheckConstraint("status IN ('found', 'not_found')", name="ck_products_status"),)


class ReportFlag(Base):
    __tablename__ = "report_flags"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20), default="open")
    region_id: Mapped[str] = mapped_column(ForeignKey("regions.id"))
    query: Mapped[str | None] = mapped_column(String(100), default=None)
    item_id: Mapped[str | None] = mapped_column(ForeignKey("items.id"), default=None)
    rule_id: Mapped[str | None] = mapped_column(String(160), default=None)
    rule_version: Mapped[int | None] = mapped_column(Integer, default=None)
    note: Mapped[str | None] = mapped_column(String(500), default=None)
    device_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[str | None] = mapped_column(String(120), default=None)
    reviewed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    __table_args__ = (
        CheckConstraint(f"kind IN ({_in(REPORT_KINDS)})", name="ck_report_flags_kind"),
        CheckConstraint(f"status IN ({_in(REPORT_STATUSES)})", name="ck_report_flags_status"),
    )


def make_engine(url: str, pool_size: int = 10, max_overflow: int = 10) -> Engine:
    return create_engine(url, pool_pre_ping=True, pool_size=pool_size, max_overflow=max_overflow, pool_recycle=1800)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)
