"""/v1 routes. Thin: validate, rate-limit, call a service, return a model."""

from __future__ import annotations

import datetime as dt
import logging
import re
import uuid
from collections.abc import Iterator
from typing import Annotated, Any

import redis
from fastapi import APIRouter, Depends, Header, Path, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import infra, services
from app.config import Settings
from app.db import Region
from app.schemas import (
    AutocompleteResponse,
    Challenge,
    Health,
    ItemDetail,
    Problem,
    ProductResponse,
    RegionCatalogue,
    RegionList,
    RegionLookup,
    ReportCreate,
    ReportReceipt,
    RuleView,
    SearchResponse,
)

log = logging.getLogger("app.api")
# Operation IDs match openapi/contract.yaml, so generated clients keep stable names.
OPERATION_IDS = {
    "health": "getHealth",
    "ready": "getReady",
    "list_regions": "listRegions",
    "lookup_region": "lookupRegion",
    "search": "search",
    "autocomplete": "autocomplete",
    "get_item": "getItem",
    "get_rule_version": "getRuleVersion",
    "get_catalogue": "getRegionCatalogue",
    "get_product": "getProduct",
    "create_challenge": "createReportChallenge",
    "create_report": "createReport",
}
router = APIRouter(generate_unique_id_function=lambda route: OPERATION_IDS.get(route.name, route.name))

POSTCODE = re.compile(r"^[A-Z]{1,2}[0-9][A-Z0-9]?\s?[0-9][A-Z]{2}$")
BARCODE = re.compile(r"^[0-9]{8,14}$")
REGION_ID = re.compile(r"^[a-z][a-z0-9-]{1,39}$")
ITEM_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,79}$")

_PROBLEM_CONTENT = {"application/problem+json": {"schema": {"$ref": "#/components/schemas/Problem"}}}
ProblemResponses: dict[int | str, dict[str, Any]] = {
    code: {"description": text, "content": _PROBLEM_CONTENT}
    for code, text in ((400, "Request is not valid"), (403, "Refused"), (404, "Not found"), (429, "Rate limited"))
}


def get_db(request: Request) -> Iterator[Session]:
    factory = request.app.state.session_factory
    with factory() as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise


def get_redis(request: Request) -> redis.Redis:
    client: redis.Redis = request.app.state.redis
    return client


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


DbSession = Annotated[Session, Depends(get_db)]
RedisClient = Annotated[redis.Redis, Depends(get_redis)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def client_ip(request: Request, settings: Settings) -> str:
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _enforce(decision: infra.RateDecision) -> None:
    if not decision.allowed:
        raise services.ApiError(
            429, "rate-limited", "Too many requests", f"Try again in {decision.retry_after_s} seconds."
        )


def _limit_read(
    request: Request,
    r: redis.Redis,
    settings: Settings,
    device_id: str | None,
    ip_limit: int,
    device_limit: int,
    scope: str,
) -> None:
    ip = client_ip(request, settings)
    minute = dt.datetime.now(dt.UTC).strftime("%Y%m%d%H%M")
    _enforce(infra.rate_limit(r, f"rl:{scope}:ip:{ip}:{minute}", ip_limit, 60))
    if device_id:
        _enforce(infra.rate_limit(r, f"rl:{scope}:dev:{device_id}:{minute}", device_limit, 60))


def _device(x_device_id: str | None) -> str | None:
    if x_device_id is None:
        return None
    try:
        return str(uuid.UUID(x_device_id))
    except ValueError:
        raise services.ApiError(400, "invalid-device-id", "X-Device-Id must be a UUID") from None


@router.get("/health", response_model=Health, tags=["ops"])
def health() -> Health:
    return Health(status="ok")


@router.get("/ready", response_model=Health, tags=["ops"], responses={503: {"model": Health}})
def ready(request: Request) -> Response:
    checks: dict[str, str] = {}
    try:
        with request.app.state.engine.connect() as conn:
            conn.execute(select(func.count()).select_from(Region))
        checks["database"] = "ok"
    except Exception:
        log.exception("readiness: database check failed")
        checks["database"] = "unavailable"
    try:
        request.app.state.redis.ping()
        checks["redis"] = "ok"
    except Exception:
        checks["redis"] = "unavailable"
    if checks["database"] != "ok":
        body = Health(status="unavailable", checks=checks)
        return JSONResponse(body.model_dump(), status_code=503)
    status = "ok" if checks["redis"] == "ok" else "degraded"
    return JSONResponse(Health(status=status, checks=checks).model_dump())


@router.get("/regions", response_model=RegionList, tags=["regions"])
def list_regions(db: DbSession, response: Response) -> RegionList:
    response.headers["Cache-Control"] = "public, max-age=300"
    rows = db.scalars(select(Region).where(Region.published.is_(True)).order_by(Region.name)).all()
    return RegionList(regions=[region_model(r) for r in rows])


@router.get("/regions/lookup", response_model=RegionLookup, tags=["regions"], responses=ProblemResponses)
def lookup_region(db: DbSession, postcode: Annotated[str, Query(max_length=10)]) -> RegionLookup:
    compact = re.sub(r"\s+", "", postcode).upper()
    if not POSTCODE.match(postcode.strip().upper()):
        raise services.ApiError(400, "invalid-postcode", "Postcode is not valid", "Use a full UK postcode.")
    outward = compact[:-3]
    # Only the outward code is used and logged. The full postcode is never stored.
    rows = db.scalars(select(Region).where(Region.published.is_(True))).all()
    matches = [r for r in rows if outward in r.postcode_districts]
    if not matches:
        raise services.ApiError(
            404,
            "no-coverage",
            "We don't cover this area yet",
            "You can ask us to add your council from the report form.",
        )
    return RegionLookup(postcode_district=outward, regions=[region_model(r) for r in matches])


@router.get("/search", response_model=SearchResponse, tags=["search"], responses=ProblemResponses)
def search(
    request: Request,
    response: Response,
    db: DbSession,
    r: RedisClient,
    settings: AppSettings,
    q: Annotated[str, Query(min_length=1, max_length=100)],
    region_id: Annotated[str, Query(pattern=REGION_ID.pattern)],
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
    x_device_id: Annotated[str | None, Header()] = None,
) -> SearchResponse:
    device = _device(x_device_id)
    _limit_read(request, r, settings, device, settings.rl_search_ip_min, settings.rl_search_device_min, "search")
    payload = services.search(db, r, settings, region_id, q, limit)
    response.headers["Cache-Control"] = "public, max-age=60"
    return SearchResponse.model_validate(payload)


@router.get("/autocomplete", response_model=AutocompleteResponse, tags=["search"], responses=ProblemResponses)
def autocomplete(
    request: Request,
    db: DbSession,
    r: RedisClient,
    settings: AppSettings,
    q: Annotated[str, Query(min_length=1, max_length=100)],
    region_id: Annotated[str, Query(pattern=REGION_ID.pattern)],
    limit: Annotated[int, Query(ge=1, le=10)] = 8,
    x_device_id: Annotated[str | None, Header()] = None,
) -> AutocompleteResponse:
    device = _device(x_device_id)
    _limit_read(request, r, settings, device, settings.rl_search_ip_min, settings.rl_search_device_min, "autocomplete")
    return AutocompleteResponse.model_validate(services.autocomplete(db, region_id, q, limit))


@router.get(
    "/regions/{region_id}/catalogue",
    response_model=RegionCatalogue,
    tags=["regions"],
    responses={**ProblemResponses, 304: {"description": "Not modified (ETag matches)"}},
)
def get_catalogue(
    request: Request,
    response: Response,
    db: DbSession,
    region_id: Annotated[str, Path(pattern=REGION_ID.pattern)],
) -> Response:
    payload = services.get_catalogue(db, region_id)
    etag = f'"rules-{payload["rules_revision"]}-{region_id}"'
    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = "public, max-age=3600"
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers={"ETag": etag, "Cache-Control": "public, max-age=3600"})
    return JSONResponse(RegionCatalogue.model_validate(payload).model_dump(mode="json"), headers=dict(response.headers))


@router.get("/items/{item_id}", response_model=ItemDetail, tags=["items"], responses=ProblemResponses)
def get_item(
    db: DbSession,
    item_id: Annotated[str, Path(pattern=ITEM_ID.pattern)],
    region_id: Annotated[str, Query(pattern=REGION_ID.pattern)],
) -> ItemDetail:
    return ItemDetail.model_validate(services.get_item(db, item_id, region_id))


@router.get("/rules/{rule_id}/versions/{version}", response_model=RuleView, tags=["rules"], responses=ProblemResponses)
def get_rule_version(
    response: Response,
    db: DbSession,
    rule_id: Annotated[str, Path(max_length=160, pattern=r"^[a-z][a-z0-9-]{1,39}:[a-z0-9][a-z0-9-]{1,79}$")],
    version: Annotated[int, Path(ge=1)],
) -> RuleView:
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return RuleView.model_validate(services.get_rule_version(db, rule_id, version))


@router.get(
    "/products/{barcode}",
    response_model=ProductResponse,
    tags=["products"],
    responses={**ProblemResponses, 503: {"model": Problem}},
)
def get_product(
    request: Request,
    response: Response,
    db: DbSession,
    r: RedisClient,
    settings: AppSettings,
    barcode: Annotated[str, Path(pattern=BARCODE.pattern)],
    region_id: Annotated[str, Query(pattern=REGION_ID.pattern)],
    x_device_id: Annotated[str | None, Header()] = None,
) -> ProductResponse:
    device = _device(x_device_id)
    _limit_read(request, r, settings, device, settings.rl_search_ip_min, settings.rl_product_device_min, "product")
    payload = services.lookup_product(db, settings, region_id, barcode)
    response.headers["Cache-Control"] = "public, max-age=300"
    return ProductResponse.model_validate(payload)


@router.post(
    "/reports/challenge",
    response_model=Challenge,
    status_code=201,
    tags=["reports"],
    responses=ProblemResponses,
)
def create_challenge(request: Request, r: RedisClient, settings: AppSettings) -> Challenge:
    ip = client_ip(request, settings)
    minute = dt.datetime.now(dt.UTC).strftime("%Y%m%d%H%M")
    _enforce(infra.rate_limit(r, f"rl:challenge:ip:{ip}:{minute}", settings.rl_challenge_ip_min, 60))
    challenge_id, nonce = infra.issue_challenge(r, settings.challenge_bits, settings.challenge_ttl_s)
    expires = dt.datetime.now(dt.UTC) + dt.timedelta(seconds=settings.challenge_ttl_s)
    return Challenge(
        challenge_id=challenge_id, nonce=nonce, difficulty_bits=settings.challenge_bits, expires_at=expires
    )


@router.post("/reports", response_model=ReportReceipt, status_code=201, tags=["reports"], responses=ProblemResponses)
def create_report(
    request: Request,
    db: DbSession,
    r: RedisClient,
    settings: AppSettings,
    body: ReportCreate,
    x_device_id: Annotated[str, Header(description="Random UUID generated on the device.")],
) -> ReportReceipt:
    device = _device(x_device_id)
    assert device is not None
    result = services.create_report(db, r, settings, body.model_dump(), device, client_ip(request, settings))
    return ReportReceipt(id=result["id"])


def region_model(r: Region) -> dict[str, Any]:
    return {
        "id": r.id,
        "name": r.name,
        "country": r.country,
        "postcode_districts": list(r.postcode_districts),
        "coverage_note": r.coverage_note,
        "bins": list(r.bins),
        "bin_notes": dict(r.bin_notes or {}),
        "sources": [{"name": r.source_name, "url": r.source_url, "source_type": r.source_type, "licence": r.licence}],
    }
