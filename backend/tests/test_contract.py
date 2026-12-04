"""Contract tests: the running app must match openapi/contract.yaml (the reviewed contract)."""

from __future__ import annotations

import yaml

from app.config import REPO_ROOT
from app.main import create_app
from tests.conftest import make_settings

CONTRACT = yaml.safe_load((REPO_ROOT / "openapi" / "contract.yaml").read_text(encoding="utf-8"))
SPEC = create_app(make_settings()).openapi()


def test_paths_and_methods_match_contract():
    contract = {("/v1" + p, m) for p, ops in CONTRACT["paths"].items() for m in ops}
    code = {(p, m) for p, ops in SPEC["paths"].items() if p.startswith("/v1") for m in ops}
    assert contract == code


def test_operation_ids_match_contract():
    for path, ops in CONTRACT["paths"].items():
        for method, op in ops.items():
            assert SPEC["paths"]["/v1" + path][method]["operationId"] == op["operationId"], (path, method)


def test_declared_error_responses_are_implemented():
    for path, ops in CONTRACT["paths"].items():
        for method, op in ops.items():
            declared = set(op["responses"])
            implemented = set(SPEC["paths"]["/v1" + path][method]["responses"])
            assert declared <= implemented, (path, method, declared - implemented)


def test_component_schemas_exist_and_required_fields_match():
    schemas = SPEC["components"]["schemas"]
    for name, schema in CONTRACT["components"]["schemas"].items():
        assert name in schemas, name
        assert set(schema.get("required", [])) == set(schemas[name].get("required", [])), name


def test_checked_in_openapi_json_is_current():
    from app.openapi_export import render

    checked_in = (REPO_ROOT / "openapi" / "openapi.json").read_text(encoding="utf-8")
    assert checked_in == render(), "run: python -m app.openapi_export"


def test_problem_responses_use_problem_json_media_type():
    resp = SPEC["paths"]["/v1/search"]["get"]["responses"]["400"]
    assert resp["content"]["application/problem+json"]
