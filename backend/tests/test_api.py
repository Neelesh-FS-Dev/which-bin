"""End-to-end API tests against Postgres and Redis."""

from __future__ import annotations

import json
import uuid

import respx
from sqlalchemy import func, select, text

from app import infra, rules_admin
from app.db import ReportFlag, RuleVersion
from tests.conftest import DATA, make_settings, seed_guildford

ME = {"X-Device-Id": str(uuid.UUID("11111111-2222-4333-8444-555555555555"))}


def _search(client, q: str, region: str = "guildford", **extra):  # type: ignore[no-untyped-def]
    return client.get("/v1/search", params={"q": q, "region_id": region, **extra})


# --- health, regions, lookup ----------------------------------------------------


def test_health_and_ready(client):  # type: ignore[no-untyped-def]
    assert client.get("/v1/health").json() == {"status": "ok", "checks": None}
    body = client.get("/v1/ready").json()
    assert body["status"] == "ok" and body["checks"] == {"database": "ok", "redis": "ok"}


def test_regions_lists_only_published(client):  # type: ignore[no-untyped-def]
    regions = client.get("/v1/regions").json()["regions"]
    assert [r["id"] for r in regions] == ["guildford"]
    guildford = regions[0]
    assert guildford["sources"][0]["url"] == "https://guildford.gov.uk/whatgoesinmybins"
    assert {b["category"] for b in guildford["bins"]} >= {"recycling", "general_waste", "food_waste"}


def test_postcode_lookup_covered_and_not_covered(client):  # type: ignore[no-untyped-def]
    ok = client.get("/v1/regions/lookup", params={"postcode": "gu1 3aa"}).json()
    assert ok["postcode_district"] == "GU1" and ok["regions"][0]["id"] == "guildford"
    miss = client.get("/v1/regions/lookup", params={"postcode": "SW1A 1AA"})
    assert miss.status_code == 404
    assert miss.headers["content-type"].startswith("application/problem+json")
    assert miss.json()["type"] == "urn:whichbin:error:no-coverage"


def test_postcode_invalid_is_400(client):  # type: ignore[no-untyped-def]
    resp = client.get("/v1/regions/lookup", params={"postcode": "BADCODE"})
    assert resp.status_code == 400 and resp.json()["type"] == "urn:whichbin:error:invalid-postcode"


# --- search ---------------------------------------------------------------------


def test_search_match_returns_bin_steps_source_and_date(client):  # type: ignore[no-untyped-def]
    body = _search(client, "tin").json()
    assert body["status"] == "match"
    group = body["groups"][0]
    assert group["bin_category"] == "recycling" and group["label"] == "Green recycling bin"
    rule = group["results"][0]["rule"]
    assert rule["preparation_steps"] == ["Empty it."]
    assert rule["source"]["url"] == "https://guildford.gov.uk/whatgoesinmybins"
    assert rule["verified_on"] == "2026-12-04"
    assert rule["confidence"] == "medium"  # council_website -> medium
    assert rule["source_excerpt"] == "Empty tins, cans and cartons"
    assert rule["status"] == "approved"
    assert body["as_of"] and body["cache"]["hit"] is False


def test_search_tin_and_can_resolve_to_same_item(client):  # type: ignore[no-untyped-def]
    a = _search(client, "tin").json()["groups"][0]["results"][0]["item"]["id"]
    b = _search(client, "can").json()["groups"][0]["results"][0]["item"]["id"]
    assert a == b == "metal-can"


def test_search_ambiguous_returns_candidates_with_rules(client):  # type: ignore[no-untyped-def]
    body = _search(client, "foil").json()
    assert body["status"] == "candidates" and body["groups"] == []
    ids = {c["item"]["id"] for c in body["candidates"]}
    assert ids == {"foil-clean", "crisp-packet-sweet-wrapper"}
    clean = next(c for c in body["candidates"] if c["item"]["id"] == "foil-clean")
    assert clean["rule"]["bin_category"] == "recycling"
    crisp = next(c for c in body["candidates"] if c["item"]["id"] == "crisp-packet-sweet-wrapper")
    assert crisp["rule"] is None  # implied rule is pending review, so it is not served


def test_search_unknown_gives_next_steps(client):  # type: ignore[no-untyped-def]
    body = _search(client, "xyzzy").json()
    assert body["status"] == "unknown"
    assert body["unknown"]["reason"] == "no_item_match"
    actions = [s["action"] for s in body["unknown"]["next_steps"]]
    assert actions == ["search_council_site", "contact_council", "report_item"]


def test_search_known_item_without_approved_rule_is_unknown_not_a_guess(client):  # type: ignore[no-untyped-def]
    body = _search(client, "cooking oil").json()
    assert body["status"] == "unknown"
    assert body["unknown"]["reason"] == "item_known_no_rule"


def test_search_is_cached_and_cache_is_marked(client):  # type: ignore[no-untyped-def]
    first = _search(client, "paint").json()
    second = _search(client, "paint").json()
    assert first["cache"]["hit"] is False
    assert second["cache"]["hit"] is True and second["cache"]["stored_at"]


def test_search_validation_errors_do_not_echo_input(client):  # type: ignore[no-untyped-def]
    resp = client.get("/v1/search", params={"q": "", "region_id": "guildford"})
    assert resp.status_code == 400
    body = resp.json()
    assert body["type"] == "urn:whichbin:error:validation"
    assert "<script>" not in resp.text


def test_search_unknown_region_is_no_coverage(client):  # type: ignore[no-untyped-def]
    resp = _search(client, "tin", region="atlantis")
    assert resp.status_code == 404 and resp.json()["type"] == "urn:whichbin:error:no-coverage"


def test_search_rate_limit_per_ip(make_client, seeded):  # type: ignore[no-untyped-def]
    client = make_client(rl_search_ip_min=3)
    with client:
        statuses = [_search(client, "tin").status_code for _ in range(4)]
    assert statuses == [200, 200, 200, 429]
    assert client.get("/v1/health").status_code == 200  # health is not rate limited


# --- rule versioning: a change never silently alters past results --------------


def test_rule_change_is_a_new_version_and_old_results_stay_reproducible(client, factory, redis_client):  # type: ignore[no-untyped-def]
    before = _search(client, "tin").json()["groups"][0]["results"][0]["rule"]
    assert before["version"] == 1

    doc = json.loads((DATA / "regions" / "guildford.json").read_text(encoding="utf-8"))
    for row in doc["rules"]:
        if row["item_id"] == "metal-can":
            row["preparation_steps"] = ["Empty it and rinse it."]
            row["source_excerpt"] = "Empty tins, cans and cartons (rinse guidance added for test)"
    from datetime import date

    from app.config import REPO_ROOT
    from app.db import Item
    from app.rules_validator import RulesValidator

    with factory() as s, s.begin():
        known = set(s.scalars(select(Item.id)))
    report = RulesValidator.from_path(REPO_ROOT / "schemas" / "region-rules.schema.json").validate(
        doc, known_item_ids=known, today=date.today()
    )
    with factory() as s, s.begin():
        summary = rules_admin.import_rules(s, doc, report, imported_by="importer-2")
    assert summary.new_versions >= 1

    # Pending version is invisible to users: the served answer does not change yet.
    still = _search(client, "tin").json()["groups"][0]["results"][0]["rule"]
    assert still["version"] == 1 and still["preparation_steps"] == ["Empty it."]

    with factory() as s, s.begin():
        rules_admin.approve(s, "guildford:metal-can", 2, "reviewer-test")

    after = _search(client, "tin").json()
    assert after["cache"]["hit"] is False  # revision bump invalidated the cache
    assert after["groups"][0]["results"][0]["rule"]["version"] == 2

    old = client.get("/v1/rules/guildford:metal-can/versions/1").json()
    assert old["preparation_steps"] == ["Empty it."] and old["status"] == "retired"
    assert old["source_excerpt"] == "Empty tins, cans and cartons"
    resp = client.get("/v1/rules/guildford:metal-can/versions/1")
    assert "immutable" in resp.headers["cache-control"]


def test_pending_version_is_not_retrievable(client, factory):  # type: ignore[no-untyped-def]
    assert client.get("/v1/rules/guildford:battery/versions/999").status_code == 404


def test_item_detail_with_and_without_rule(client):  # type: ignore[no-untyped-def]
    with_rule = client.get("/v1/items/metal-can", params={"region_id": "guildford"}).json()
    assert with_rule["rule"]["bin_category"] == "recycling" and with_rule["unknown"] is None
    no_rule = client.get("/v1/items/cooking-oil", params={"region_id": "guildford"}).json()
    assert no_rule["rule"] is None and no_rule["unknown"]["reason"] == "item_known_no_rule"
    assert client.get("/v1/items/not-an-item", params={"region_id": "guildford"}).status_code == 404


def test_autocomplete_only_suggests_items_with_approved_rules(client):  # type: ignore[no-untyped-def]
    ids = {
        s["item_id"]
        for s in client.get("/v1/autocomplete", params={"q": "c", "region_id": "guildford"}).json()["suggestions"]
    }
    assert "metal-can" in ids
    assert "cooking-oil" not in ids  # no approved rule, so it is not offered


# --- ops, headers, errors ---------------------------------------------------------


def test_security_headers_and_request_id(client):  # type: ignore[no-untyped-def]
    resp = client.get("/v1/health", headers={"X-Request-ID": "abc12345-test"})
    assert resp.headers["x-request-id"] == "abc12345-test"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["referrer-policy"] == "no-referrer"
    bad = client.get("/v1/health", headers={"X-Request-ID": "x y"})
    assert bad.headers["x-request-id"] != "x y"


def test_cors_is_strict(make_client):  # type: ignore[no-untyped-def]
    client = make_client(cors_origins=["https://app.example.invalid"])
    with client:
        allowed = client.options(
            "/v1/search", headers={"Origin": "https://app.example.invalid", "Access-Control-Request-Method": "GET"}
        )
        other = client.options(
            "/v1/search", headers={"Origin": "https://evil.example.invalid", "Access-Control-Request-Method": "GET"}
        )
    assert allowed.headers.get("access-control-allow-origin") == "https://app.example.invalid"
    assert "access-control-allow-origin" not in other.headers


def test_invalid_device_id_is_400(client):  # type: ignore[no-untyped-def]
    resp = client.get("/v1/search", params={"q": "tin", "region_id": "guildford"}, headers={"X-Device-Id": "nope"})
    assert resp.status_code == 400


def test_metrics_endpoint_exposes_kpis(client):  # type: ignore[no-untyped-def]
    _search(client, "tin")
    text_body = client.get("/metrics").text
    assert "whichbin_search_total" in text_body
    assert "whichbin_provider_latency_seconds" in text_body


def test_openapi_has_v1_paths(client):  # type: ignore[no-untyped-def]
    spec = client.get("/openapi.json").json()
    assert "/v1/search" in spec["paths"] and "/v1/reports" in spec["paths"]


def test_redis_outage_fails_open_for_search(engine, factory, seeded, make_client):  # type: ignore[no-untyped-def]
    """Cache and rate-limit errors are tolerated; the answer still comes from Postgres."""
    client = make_client(redis_url="redis://127.0.0.1:6399/0")  # nothing listens here
    with client:
        resp = client.get("/v1/search", params={"q": "tin", "region_id": "guildford"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "match"


# --- products (Open Food Facts mocked at the HTTP layer) --------------------------

OFF_URL = r"https://world\.openfoodfacts\.org/api/v2/product/\d+\.json.*"


def test_product_found_maps_to_bin_with_attribution(client, redis_client):  # type: ignore[no-untyped-def]
    body = {
        "status": 1,
        "product": {
            "product_name": "Heinz Baked Beans 400g",
            "brands": "Heinz",
            "categories": "Beans",
            "image_front_small_url": None,
        },
    }
    with respx.mock(assert_all_called=False) as mock:
        route = mock.get(url__regex=OFF_URL).respond(json=body)
        first = client.get("/v1/products/5901234123457", params={"region_id": "guildford"}).json()
        second = client.get("/v1/products/5901234123457", params={"region_id": "guildford"}).json()
    assert route.call_count == 1  # second lookup served from the products table
    assert first["status"] == "found"
    assert first["product"]["name"] == "Heinz Baked Beans 400g"
    assert first["result"]["item"]["id"] == "rice-pasta-beans"
    assert first["result"]["match"]["method"] == "product_name"
    assert first["result"]["rule"]["bin_category"] == "food_waste"
    assert "Open Food Facts" in first["attribution"]
    assert second["result"]["item"]["id"] == "rice-pasta-beans"


def test_product_ambiguous_name_returns_candidates(client):  # type: ignore[no-untyped-def]
    body = {"status": 1, "product": {"product_name": "Clean Foil Wrap", "brands": "X"}}
    with respx.mock() as mock:
        mock.get(url__regex=OFF_URL).respond(json=body)
        resp = client.get("/v1/products/036000291452", params={"region_id": "guildford"}).json()
    assert resp["status"] == "ambiguous" and resp["result"] is None
    assert {c["item"]["id"] for c in resp["candidates"]} == {"foil-clean", "crisp-packet-sweet-wrapper"}


def test_product_not_found_is_negative_cached(client):  # type: ignore[no-untyped-def]
    with respx.mock() as mock:
        route = mock.get(url__regex=OFF_URL).respond(json={"status": 0})
        a = client.get("/v1/products/96385074", params={"region_id": "guildford"}).json()
        b = client.get("/v1/products/96385074", params={"region_id": "guildford"}).json()
    assert a["status"] == b["status"] == "not_found"
    assert route.call_count == 1


def test_product_provider_outage_is_503_problem(client):  # type: ignore[no-untyped-def]
    with respx.mock() as mock:
        mock.get(url__regex=OFF_URL).respond(status_code=500)
        resp = client.get("/v1/products/5901234123457", params={"region_id": "guildford"})
    assert resp.status_code == 503
    assert resp.json()["type"] == "urn:whichbin:error:provider-unavailable"


def test_product_invalid_barcode_checksum_is_400(client):  # type: ignore[no-untyped-def]
    resp = client.get("/v1/products/5901234123458", params={"region_id": "guildford"})
    assert resp.status_code == 400 and resp.json()["type"] == "urn:whichbin:error:invalid-barcode"


# --- reports: proof of work, honeypot, rate limit, review queue -----------------


def _challenge(client):  # type: ignore[no-untyped-def]
    resp = client.post("/v1/reports/challenge")
    assert resp.status_code == 201
    return resp.json()


def _solve(nonce: str, bits: int) -> str:
    i = 0
    while not infra.verify_pow(nonce, str(i), bits):
        i += 1
    return str(i)


def _report_body(challenge, **extra):  # type: ignore[no-untyped-def]
    body = {
        "kind": "incorrect_result",
        "region_id": "guildford",
        "query": "tin",
        "item_id": "metal-can",
        "rule_version_id": "guildford:metal-can:1",
        "note": "Bin label looks wrong",
        "challenge_id": challenge["challenge_id"],
        "solution": _solve(challenge["nonce"], challenge["difficulty_bits"]),
    }
    body.update(extra)
    return body


def test_report_goes_to_review_queue_and_never_changes_rules(client, factory):  # type: ignore[no-untyped-def]
    with factory() as s:
        versions_before = s.scalar(select(func.count()).select_from(RuleVersion))
    resp = client.post("/v1/reports", json=_report_body(_challenge(client)), headers=ME)
    assert resp.status_code == 201
    receipt = resp.json()
    assert receipt["status"] == "received"
    assert "can't promise a specific response time" in receipt["message"]
    with factory() as s:
        assert s.scalar(select(func.count()).select_from(RuleVersion)) == versions_before
        flag = s.scalar(select(ReportFlag).where(ReportFlag.id == uuid.UUID(receipt["id"])))
        assert flag is not None and flag.status == "open"
        assert flag.device_hash != ME["X-Device-Id"] and len(flag.device_hash) == 64  # HMAC, not the raw id
        assert flag.rule_version == 1


def test_report_challenge_is_single_use(client):  # type: ignore[no-untyped-def]
    ch = _challenge(client)
    body = _report_body(ch)
    assert client.post("/v1/reports", json=body, headers=ME).status_code == 201
    assert client.post("/v1/reports", json=body, headers=ME).status_code == 403


def test_report_wrong_solution_is_refused(client):  # type: ignore[no-untyped-def]
    ch = _challenge(client)
    body = _report_body(ch, solution="definitely-wrong-solution-0")
    assert client.post("/v1/reports", json=body, headers=ME).status_code == 403


def test_report_honeypot_is_refused(client):  # type: ignore[no-untyped-def]
    ch = _challenge(client)
    assert (
        client.post("/v1/reports", json=_report_body(ch, website="http://spam.example"), headers=ME).status_code == 403
    )


def test_report_rejects_unknown_item_and_extra_fields(client):  # type: ignore[no-untyped-def]
    ch = _challenge(client)
    assert client.post("/v1/reports", json=_report_body(ch, item_id="made-up"), headers=ME).status_code == 400
    ch2 = _challenge(client)
    body = _report_body(ch2, email="someone@example.invalid")
    assert client.post("/v1/reports", json=body, headers=ME).status_code == 400  # no personal fields accepted


def test_report_requires_device_id(client):  # type: ignore[no-untyped-def]
    resp = client.post("/v1/reports", json=_report_body(_challenge(client)))
    assert resp.status_code == 400


def test_report_rate_limit_per_device(make_client, seeded):  # type: ignore[no-untyped-def]
    client = make_client(rl_report_device_hour=2, rl_report_ip_hour=100)
    with client:
        codes = []
        for _ in range(3):
            codes.append(client.post("/v1/reports", json=_report_body(_challenge(client)), headers=ME).status_code)
    assert codes == [201, 201, 429]


def test_redis_outage_fails_closed_for_reports(make_client, seeded):  # type: ignore[no-untyped-def]
    client = make_client(redis_url="redis://127.0.0.1:6399/0")
    with client:
        resp = client.post("/v1/reports/challenge")
    assert resp.status_code == 500  # challenge storage failed closed; nothing is accepted without it


def test_pow_helper_matches_definition():
    assert infra.verify_pow("n", "x", 0)
    assert infra._leading_zero_bits(b"\x00\x0f") == 12
    assert infra._leading_zero_bits(b"\x80") == 0


def test_settings_guard_refuses_unsafe_production():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="DEVICE_HASH_SECRET"):
        make_settings(app_env="production", device_hash_secret="dev-only-secret-change-me", off_contact="ops")
    with pytest.raises(ValidationError, match="OFF_CONTACT"):
        make_settings(app_env="production", device_hash_secret="a-real-secret", off_contact="")
    ok = make_settings(app_env="production", device_hash_secret="a-real-secret", off_contact="ops")
    assert ok.app_env == "production"


def test_publish_refuses_unverified_licence(factory):  # type: ignore[no-untyped-def]
    seed_guildford(factory, publish=False)
    import pytest

    with factory() as s, s.begin(), pytest.raises(rules_admin.ReviewError, match="unverified"):
        rules_admin.set_published(s, "guildford", True, accept_unverified_licence=False)


def test_text_sql_sanity(engine):  # type: ignore[no-untyped-def]
    with engine.connect() as conn:
        assert conn.execute(text("select 1")).scalar() == 1


# --- offline catalogue ---------------------------------------------------------


def test_catalogue_contains_items_aliases_and_approved_rules(client):  # type: ignore[no-untyped-def]
    body = client.get("/v1/regions/guildford/catalogue").json()
    assert body["region_id"] == "guildford" and body["rules_revision"] >= 1
    ids = {i["id"] for i in body["items"]}
    assert "metal-can" in ids and "cooking-oil" not in ids  # only items with approved rules
    metal = next(i for i in body["items"] if i["id"] == "metal-can")
    assert "tin" in metal["aliases"] and "can" in metal["aliases"]
    assert {r["item_id"] for r in body["rules"]} == ids


def test_catalogue_etag_and_not_modified(client):  # type: ignore[no-untyped-def]
    first = client.get("/v1/regions/guildford/catalogue")
    etag = first.headers["etag"]
    again = client.get("/v1/regions/guildford/catalogue", headers={"If-None-Match": etag})
    assert again.status_code == 304 and again.content == b""
    assert "max-age=3600" in first.headers["cache-control"]


def test_catalogue_changes_after_approval(client, factory):  # type: ignore[no-untyped-def]
    etag = client.get("/v1/regions/guildford/catalogue").headers["etag"]
    # The implied 'crisp packet' rule is pending until a reviewer approves it.
    from datetime import date

    from app.config import REPO_ROOT
    from app.db import Item
    from app.rules_admin import approve, import_rules
    from app.rules_validator import RulesValidator

    doc = json.loads((DATA / "regions" / "guildford.json").read_text(encoding="utf-8"))
    with factory() as s:
        known = set(s.scalars(select(Item.id)))
    report = RulesValidator.from_path(REPO_ROOT / "schemas" / "region-rules.schema.json").validate(
        doc, known_item_ids=known, today=date.today()
    )
    with factory() as s, s.begin():
        import_rules(s, doc, report, imported_by="importer-3")
    with factory() as s, s.begin():
        approve(s, "guildford:crisp-packet-sweet-wrapper", 1, "reviewer-test")
    changed = client.get("/v1/regions/guildford/catalogue", headers={"If-None-Match": etag})
    assert changed.status_code == 200
    assert "crisp-packet-sweet-wrapper" in {r["item_id"] for r in changed.json()["rules"]}


def test_catalogue_unknown_region_is_404(client):  # type: ignore[no-untyped-def]
    assert client.get("/v1/regions/atlantis/catalogue").status_code == 404


def test_access_log_carries_request_id(client):  # type: ignore[no-untyped-def]
    import io
    import json as _json
    import logging

    from app import observability as obs

    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    handler.setFormatter(obs.JsonFormatter())
    logger = logging.getLogger("app.main")
    previous_level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)  # test settings run at WARNING
    try:
        rid = "req-test-12345"
        res = client.get("/v1/health", headers={"X-Request-ID": rid})
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)
    assert res.headers["x-request-id"] == rid
    lines = [_json.loads(line) for line in buf.getvalue().splitlines() if line.strip()]
    access = [entry for entry in lines if entry.get("path") == "/v1/health"]
    assert access and access[-1]["request_id"] == rid
