"""Maintainer CLI: load items, validate and import council rules, review, publish, and triage reports.

Examples:
  python -m app.cli items load
  python -m app.cli rules validate ../data/regions/guildford.json
  python -m app.cli rules import ../data/regions/guildford.json --by seed-import
  python -m app.cli rules pending guildford
  python -m app.cli rules approve guildford --basis explicit --by maintainer-a
  python -m app.cli regions publish guildford --accept-unverified-licence   # development only
  python -m app.cli reports list --status open

Exit codes: 0 ok; 1 failed (region errors, refused review); 2 ok but some rows were rejected.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import rules_admin
from app.config import Settings, get_settings
from app.db import Item, ReportFlag, make_engine, make_session_factory
from app.rules_validator import RulesValidator

EXIT_OK, EXIT_FAILED, EXIT_REJECTED = 0, 1, 2


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _catalogue_ids(settings: Settings) -> set[str]:
    return {i["id"] for i in _load_json(settings.data_dir / "items.json")["items"]}


def _print(obj: Any) -> None:
    print(json.dumps(obj, indent=2, default=str))


def _session(settings: Settings) -> tuple[Any, Session]:
    engine = make_engine(settings.database_url)
    return engine, make_session_factory(engine)()


def cmd_items_load(args: argparse.Namespace, settings: Settings) -> int:
    doc = _load_json(Path(args.file) if args.file else settings.data_dir / "items.json")
    engine, session = _session(settings)
    try:
        with session.begin():
            count = rules_admin.load_items(session, doc)
    finally:
        session.close()
        engine.dispose()
    print(f"loaded {count} items")
    return EXIT_OK


def cmd_rules_validate(args: argparse.Namespace, settings: Settings) -> int:
    validator = RulesValidator.from_path(settings.schema_path)
    doc = _load_json(Path(args.file))
    report = validator.validate(doc, known_item_ids=_catalogue_ids(settings), today=date.today())
    _print(report.to_dict())
    if report.region_errors:
        return EXIT_FAILED
    return EXIT_OK if report.ok else EXIT_REJECTED


def cmd_rules_import(args: argparse.Namespace, settings: Settings) -> int:
    validator = RulesValidator.from_path(settings.schema_path)
    doc = _load_json(Path(args.file))
    engine, session = _session(settings)
    try:
        with session.begin():
            known = set(session.scalars(select(Item.id)))
        if not known:
            print("catalogue is empty: run `items load` first", file=sys.stderr)
            return EXIT_FAILED
        report = validator.validate(doc, known_item_ids=known, today=date.today())
        if report.region_errors:
            _print(report.to_dict())
            return EXIT_FAILED
        with session.begin():
            summary = rules_admin.import_rules(session, doc, report, imported_by=args.by)
        _print({"validation": report.to_dict(), "import": summary.__dict__})
    finally:
        session.close()
        engine.dispose()
    return EXIT_OK if report.ok else EXIT_REJECTED


def cmd_rules_pending(args: argparse.Namespace, settings: Settings) -> int:
    engine, session = _session(settings)
    try:
        rows = rules_admin.pending(session, args.region)
        _print(
            [
                {
                    "rule_id": r.rule_id,
                    "version": r.version,
                    "bin_category": r.bin_category,
                    "basis": r.basis,
                    "imported_by": r.imported_by,
                    "preparation_steps": r.preparation_steps,
                    "source_excerpt": r.source_excerpt,
                }
                for r in rows
            ]
        )
    finally:
        session.close()
        engine.dispose()
    return EXIT_OK


def cmd_rules_approve(args: argparse.Namespace, settings: Settings) -> int:
    engine, session = _session(settings)
    approved, failed = [], []
    try:
        for row in rules_admin.pending(session, args.region):
            if args.item and row.rule_id.split(":", 1)[1] != args.item:
                continue
            if args.basis and row.basis != args.basis:
                continue
            try:
                with session.begin_nested():
                    rules_admin.approve(session, row.rule_id, row.version, args.by)
                approved.append(f"{row.rule_id} v{row.version}")
            except rules_admin.ReviewError as exc:
                failed.append({"rule_id": row.rule_id, "version": row.version, "error": str(exc)})
        session.commit()
    finally:
        session.close()
        engine.dispose()
    _print({"approved": approved, "refused": failed})
    return EXIT_FAILED if failed and not approved else EXIT_OK


def cmd_rules_reject(args: argparse.Namespace, settings: Settings) -> int:
    engine, session = _session(settings)
    try:
        with session.begin():
            row = rules_admin.reject(session, f"{args.region}:{args.item}", args.version, args.by, args.reason)
        print(f"rejected {row.rule_id} v{row.version}")
    except rules_admin.ReviewError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_FAILED
    finally:
        session.close()
        engine.dispose()
    return EXIT_OK


def cmd_regions_publish(args: argparse.Namespace, settings: Settings, published: bool) -> int:
    engine, session = _session(settings)
    try:
        with session.begin():
            region = rules_admin.set_published(
                session, args.region, published, accept_unverified_licence=args.accept_unverified_licence
            )
        print(f"{region.id}: published={region.published}")
    except rules_admin.ReviewError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_FAILED
    finally:
        session.close()
        engine.dispose()
    return EXIT_OK


def cmd_reports_list(args: argparse.Namespace, settings: Settings) -> int:
    engine, session = _session(settings)
    try:
        q = select(ReportFlag).order_by(ReportFlag.created_at.desc()).limit(args.limit)
        if args.status:
            q = q.where(ReportFlag.status == args.status)
        _print(
            [
                {
                    "id": str(r.id),
                    "kind": r.kind,
                    "status": r.status,
                    "region_id": r.region_id,
                    "query": r.query,
                    "item_id": r.item_id,
                    "rule_id": r.rule_id,
                    "rule_version": r.rule_version,
                    "note": r.note,
                    "created_at": r.created_at,
                }
                for r in session.scalars(q)
            ]
        )
    finally:
        session.close()
        engine.dispose()
    return EXIT_OK


def cmd_reports_set_status(args: argparse.Namespace, settings: Settings) -> int:
    """Triage only. Reports never change rules; a rule change goes through import and approval."""
    import datetime as dt
    import uuid

    engine, session = _session(settings)
    try:
        with session.begin():
            row = session.get(ReportFlag, uuid.UUID(args.id))
            if row is None:
                print("no such report", file=sys.stderr)
                return EXIT_FAILED
            row.status = args.status
            row.reviewed_by = args.by
            row.reviewed_at = dt.datetime.now(dt.UTC)
        print(f"{row.id}: {row.status}")
    finally:
        session.close()
        engine.dispose()
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="which-bin")
    top = p.add_subparsers(dest="group", required=True)

    items = top.add_parser("items").add_subparsers(dest="cmd", required=True)
    items_load = items.add_parser("load")
    items_load.add_argument("--file")

    rules = top.add_parser("rules").add_subparsers(dest="cmd", required=True)
    v = rules.add_parser("validate")
    v.add_argument("file")
    i = rules.add_parser("import")
    i.add_argument("file")
    i.add_argument("--by", required=True)
    pend = rules.add_parser("pending")
    pend.add_argument("region")
    a = rules.add_parser("approve")
    a.add_argument("region")
    a.add_argument("--item")
    a.add_argument("--basis", choices=["explicit", "implied"])
    a.add_argument("--by", required=True)
    rj = rules.add_parser("reject")
    rj.add_argument("region")
    rj.add_argument("--item", required=True)
    rj.add_argument("--version", type=int, required=True)
    rj.add_argument("--reason", required=True)
    rj.add_argument("--by", required=True)

    regions = top.add_parser("regions").add_subparsers(dest="cmd", required=True)
    pub = regions.add_parser("publish")
    pub.add_argument("region")
    pub.add_argument(
        "--accept-unverified-licence",
        action="store_true",
        help="development only; unverified-licence regions must not be published",
    )
    unpub = regions.add_parser("unpublish")
    unpub.add_argument("region")
    unpub.add_argument("--accept-unverified-licence", action="store_true", help=argparse.SUPPRESS)

    reports = top.add_parser("reports").add_subparsers(dest="cmd", required=True)
    rl = reports.add_parser("list")
    rl.add_argument("--status")
    rl.add_argument("--limit", type=int, default=50)
    rs = reports.add_parser("set-status")
    rs.add_argument("id")
    rs.add_argument("status", choices=["open", "triaged", "accepted", "rejected", "duplicate"])
    rs.add_argument("--by", required=True)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    if args.group == "items":
        return cmd_items_load(args, settings)
    if args.group == "rules":
        handlers = {
            "validate": cmd_rules_validate,
            "import": cmd_rules_import,
            "pending": cmd_rules_pending,
            "approve": cmd_rules_approve,
            "reject": cmd_rules_reject,
        }
        return handlers[args.cmd](args, settings)
    if args.group == "regions":
        return cmd_regions_publish(args, settings, published=args.cmd == "publish")
    handlers = {"list": cmd_reports_list, "set-status": cmd_reports_set_status}
    return handlers[args.cmd](args, settings)


if __name__ == "__main__":
    raise SystemExit(main())
