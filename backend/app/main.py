"""Application factory: middleware, error handling, lifecycle, metrics."""

from __future__ import annotations

import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app import observability as obs
from app.api import router
from app.config import Settings, get_settings
from app.db import make_engine, make_session_factory
from app.infra import make_redis
from app.services import ApiError

log = logging.getLogger("app.main")
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")
PROBLEM = "application/problem+json"


def _problem(request: Request, status: int, slug: str, title: str, detail: str | None = None) -> JSONResponse:
    body: dict[str, Any] = {
        "type": f"urn:whichbin:error:{slug}",
        "title": title,
        "status": status,
        "request_id": obs.request_id_var.get(),
    }
    if detail:
        body["detail"] = detail
    return JSONResponse(body, status_code=status, media_type=PROBLEM)


class RequestContextMiddleware:
    """Pure ASGI (not BaseHTTPMiddleware, which adds per-request overhead): request ID, security headers, access log."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = Headers(scope=scope).get("x-request-id", "")
        rid = incoming if REQUEST_ID_RE.match(incoming) else str(uuid.uuid4())
        token = obs.request_id_var.set(rid)
        started = time.perf_counter()
        status_code = 500
        is_https = scope.get("scheme") == "https"

        async def send_with_headers(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = rid
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
                if "cache-control" not in headers:
                    headers["Cache-Control"] = "no-store"
                if is_https:
                    headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        finally:
            # Log before resetting the context, or the access line loses its request_id.
            log.info(
                "request",
                extra={
                    "method": scope.get("method"),
                    "path": scope.get("path"),
                    "status": status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                },
            )
            obs.request_id_var.reset(token)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    obs.configure_logging(settings.log_level)
    obs.init_tracing(settings)
    obs.init_sentry(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings
        app.state.engine = make_engine(settings.database_url, settings.db_pool_size, settings.db_max_overflow)
        app.state.session_factory = make_session_factory(app.state.engine)
        app.state.redis = make_redis(settings.redis_url)
        log.info("service started", extra={"app_env": settings.app_env})
        try:
            yield
        finally:
            # Graceful shutdown: uvicorn stops accepting, in-flight requests finish, then pools close.
            app.state.redis.close()
            app.state.engine.dispose()
            log.info("service stopped")

    app = FastAPI(
        title="Which Bin API",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url=None,
        openapi_url="/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Device-Id", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Cache-Control"],
        allow_credentials=False,
        max_age=600,
    )

    app.add_middleware(RequestContextMiddleware)

    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError) -> JSONResponse:
        return _problem(request, exc.status, exc.slug, exc.title, exc.detail)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Never echo the input back: it may contain user text.
        fields = sorted({".".join(str(p) for p in e["loc"][1:]) for e in exc.errors()})
        return _problem(
            request,
            400,
            "validation",
            "Request is not valid",
            f"Check these fields: {', '.join(fields) or 'request'}.",
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _problem(request, exc.status_code, "http-error", str(exc.detail))

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error")
        return _problem(request, 500, "internal", "Something went wrong", "Please try again.")

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        # Serve on the internal network only; do not expose publicly.
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    app.include_router(router, prefix="/v1")

    def _openapi() -> dict[str, Any]:
        # FastAPI's default 422 shape is not what we return; errors are problem+json with 400 (see api.py).
        if app.openapi_schema is None:
            schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
            for path_item in schema["paths"].values():
                for operation in path_item.values():
                    if isinstance(operation, dict):
                        operation.get("responses", {}).pop("422", None)
            schema["components"]["schemas"].pop("HTTPValidationError", None)
            schema["components"]["schemas"].pop("ValidationError", None)
            app.openapi_schema = schema
        return app.openapi_schema

    app.openapi = _openapi  # type: ignore[method-assign]
    return app


# Run with: uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000
