"""Integration fixtures: real PostgreSQL (migrated with Alembic) and real Redis, both local dev instances.

Set TEST_DATABASE_URL and TEST_REDIS_URL to point elsewhere (CI does this with service containers).
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.engine import Engine

from app import rules_admin
from app.config import REPO_ROOT, Settings
from app.db import Item, make_engine, make_session_factory
from app.infra import make_redis
from app.main import create_app
from app.rules_validator import RulesValidator

TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://postgres@127.0.0.1:5433/whichbin_test")
TEST_REDIS = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:6380/15")
BACKEND = REPO_ROOT / "backend"
DATA = REPO_ROOT / "data"


def make_settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "app_env": "test",
        "database_url": TEST_DB,
        "redis_url": TEST_REDIS,
        "device_hash_secret": "test-secret",
        "challenge_bits": 12,
        "off_contact": "ops-placeholder",
        "log_level": "WARNING",
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)


@pytest.fixture(scope="session")
def migrated_db() -> Iterator[None]:
    os.environ["DATABASE_URL"] = TEST_DB
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture
def engine(migrated_db: None) -> Iterator[Engine]:
    eng = make_engine(TEST_DB)
    with eng.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE report_flags, rule_audit, rule_versions, rules, item_aliases, items, regions, meta, products "
                "RESTART IDENTITY CASCADE"
            )
        )
    yield eng
    eng.dispose()


@pytest.fixture
def redis_client():  # type: ignore[no-untyped-def]
    r = make_redis(TEST_REDIS)
    r.flushdb()
    yield r
    r.flushdb()
    r.close()


@pytest.fixture
def factory(engine: Engine):  # type: ignore[no-untyped-def]
    return make_session_factory(engine)


def seed_guildford(factory, *, publish: bool = True) -> None:  # type: ignore[no-untyped-def]
    """Load items, import the Guildford file, approve explicit rows (second person), and publish."""
    items_doc = json.loads((DATA / "items.json").read_text(encoding="utf-8"))
    rules_doc = json.loads((DATA / "regions" / "guildford.json").read_text(encoding="utf-8"))
    validator = RulesValidator.from_path(REPO_ROOT / "schemas" / "region-rules.schema.json")
    with factory() as s, s.begin():
        rules_admin.load_items(s, items_doc)
    with factory() as s, s.begin():
        known = set(s.scalars(select(Item.id)))
        report = validator.validate(rules_doc, known_item_ids=known, today=date.today())
        rules_admin.import_rules(s, rules_doc, report, imported_by="seed-import")
    with factory() as s, s.begin():
        for row in rules_admin.pending(s, "guildford"):
            if row.basis == "explicit":
                rules_admin.approve(s, row.rule_id, row.version, "reviewer-test")
    if publish:
        with factory() as s, s.begin():
            rules_admin.set_published(s, "guildford", True, accept_unverified_licence=True)


@pytest.fixture
def seeded(factory):  # type: ignore[no-untyped-def]
    seed_guildford(factory)
    return factory


@pytest.fixture
def client(engine: Engine, redis_client, seeded) -> Iterator[TestClient]:  # type: ignore[no-untyped-def]
    app = create_app(make_settings())
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def make_client(engine: Engine, redis_client):  # type: ignore[no-untyped-def]
    """Build a client with custom settings (for rate limits and so on). Use after seeding."""

    def _make(**overrides: Any) -> TestClient:
        app = create_app(make_settings(**overrides))
        return TestClient(app, raise_server_exceptions=False)

    return _make
