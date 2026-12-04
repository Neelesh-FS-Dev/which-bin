"""CLI tests: the maintainer workflow end to end, against the test database."""

from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy import select

from app import cli
from app.db import ReportFlag, Rule, RuleVersion
from tests.conftest import DATA, TEST_DB

GUILDFORD = str(DATA / "regions" / "guildford.json")


@pytest.fixture
def cli_env(monkeypatch: pytest.MonkeyPatch, engine) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("DATABASE_URL", TEST_DB)
    monkeypatch.setenv("DEVICE_HASH_SECRET", "test-secret")
    monkeypatch.setenv("OFF_CONTACT", "ops-placeholder")


def run(*argv: str) -> int:
    return cli.main(list(argv))


def test_validate_real_file_is_ok_without_database(cli_env, capsys) -> None:  # type: ignore[no-untyped-def]
    assert run("rules", "validate", GUILDFORD) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["accepted_rows"] > 0


def test_validate_reports_rejections_with_exit_2(cli_env, tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    doc = json.loads((DATA / "regions" / "guildford.json").read_text(encoding="utf-8"))
    doc["rules"].append(
        {
            "item_id": "nope",
            "bin_category": "recycling",
            "preparation_steps": [],
            "basis": "explicit",
            "source_excerpt": "x y z",
        }
    )
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert run("rules", "validate", str(path)) == 2
    assert "not in the item catalogue" in capsys.readouterr().out


def test_validate_region_error_is_exit_1(cli_env, tmp_path) -> None:  # type: ignore[no-untyped-def]
    doc = json.loads((DATA / "regions" / "guildford.json").read_text(encoding="utf-8"))
    doc["region"]["postcode_districts"] = ["bad"]
    path = tmp_path / "region-bad.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert run("rules", "validate", str(path)) == 1


def test_full_review_workflow(cli_env, factory, capsys) -> None:  # type: ignore[no-untyped-def]
    assert run("items", "load") == 0
    assert run("rules", "import", GUILDFORD, "--by", "seed-import") == 0
    capsys.readouterr()

    # Importer cannot approve their own rows (two-person review).
    assert run("rules", "approve", "guildford", "--basis", "explicit", "--by", "seed-import") == 1
    refused = json.loads(capsys.readouterr().out)
    assert refused["approved"] == [] and "two-person" in refused["refused"][0]["error"]

    # A different reviewer approves explicit rows only.
    assert run("rules", "approve", "guildford", "--basis", "explicit", "--by", "reviewer-b") == 0
    approved = json.loads(capsys.readouterr().out)["approved"]
    assert "guildford:metal-can v1" in approved
    assert all("implied" not in a for a in approved)

    assert run("rules", "pending", "guildford") == 0
    pending = json.loads(capsys.readouterr().out)
    assert pending and all(p["basis"] == "implied" for p in pending)

    # Reject one pending implied row with a reason.
    target = pending[0]
    item = target["rule_id"].split(":", 1)[1]
    assert (
        run(
            "rules",
            "reject",
            "guildford",
            "--item",
            item,
            "--version",
            str(target["version"]),
            "--reason",
            "checked, wrong bin",
            "--by",
            "reviewer-b",
        )
        == 0
    )
    # Rejecting it again is refused.
    assert (
        run(
            "rules",
            "reject",
            "guildford",
            "--item",
            item,
            "--version",
            str(target["version"]),
            "--reason",
            "again",
            "--by",
            "reviewer-b",
        )
        == 1
    )
    capsys.readouterr()

    # Publishing an unverified-licence region is refused; the development flag allows it.
    assert run("regions", "publish", "guildford") == 1
    assert run("regions", "publish", "guildford", "--accept-unverified-licence") == 0
    assert run("regions", "unpublish", "guildford") == 0


def test_import_needs_items_first(cli_env, capsys) -> None:  # type: ignore[no-untyped-def]
    # The engine fixture truncates tables, so the catalogue is empty here.
    assert run("rules", "import", GUILDFORD, "--by", "seed-import") == 1
    assert "catalogue is empty" in capsys.readouterr().err


def test_approve_unknown_and_empty_approver(cli_env, factory, capsys) -> None:  # type: ignore[no-untyped-def]
    from tests.conftest import seed_guildford

    seed_guildford(factory, publish=False)
    assert run("rules", "approve", "guildford", "--item", "metal-can", "--by", "  ") == 0  # nothing pending
    out = json.loads(capsys.readouterr().out)
    assert out == {"approved": [], "refused": []}


def test_report_triage_and_list(cli_env, factory, capsys) -> None:  # type: ignore[no-untyped-def]
    from datetime import UTC, datetime

    from tests.conftest import seed_guildford

    seed_guildford(factory, publish=True)
    rid = uuid.uuid4()
    with factory() as s, s.begin():
        s.add(
            ReportFlag(
                id=rid,
                kind="other",
                status="open",
                region_id="guildford",
                device_hash="h" * 64,
                created_at=datetime.now(UTC),
                note="hello",
            )
        )
    assert run("reports", "list", "--status", "open") == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed[0]["id"] == str(rid)
    assert run("reports", "set-status", str(rid), "triaged", "--by", "reviewer-b") == 0
    assert run("reports", "set-status", str(uuid.uuid4()), "triaged", "--by", "reviewer-b") == 1
    with factory() as s:
        flag = s.get(ReportFlag, rid)
        assert flag is not None and flag.status == "triaged" and flag.reviewed_by == "reviewer-b"
        # Triage never touches rules.
        assert s.scalar(select(RuleVersion.id).join(Rule, Rule.id == RuleVersion.rule_id).limit(1)) is not None


def test_publish_missing_region(cli_env, capsys) -> None:  # type: ignore[no-untyped-def]
    assert run("regions", "publish", "atlantis") == 1
    assert "unknown region" in capsys.readouterr().err
