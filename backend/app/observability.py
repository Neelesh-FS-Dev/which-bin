"""Logs with request IDs, Prometheus metrics for the product KPIs, tracing and error reporting.

- Logs are JSON, one object per line, with request_id on every line written during a request.
- Metrics: search outcomes (hit rate, unknown rate), barcode outcomes (match rate), provider latency.
- Tracing uses OpenTelemetry. It is a no-op unless OTEL_EXPORTER_OTLP_ENDPOINT is set.
- Sentry is enabled only when SENTRY_DSN is set. Request bodies are not sent.
"""

from __future__ import annotations

import contextvars
import json
import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from opentelemetry import trace
from prometheus_client import Counter, Histogram

from app.config import Settings

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

_RESERVED = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_var.get(),
        }
        for key, value in record.__dict__.items():
            if key not in _RESERVED and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())


SEARCH_TOTAL = Counter("whichbin_search_total", "Search requests by outcome", ["outcome", "cached"])
UNKNOWN_TOTAL = Counter("whichbin_unknown_total", "Answers with no usable rule, by reason", ["reason"])
BARCODE_TOTAL = Counter("whichbin_barcode_total", "Barcode lookups by outcome", ["outcome"])
REPORT_TOTAL = Counter("whichbin_report_total", "Reports received by kind", ["kind"])
CACHE_ERRORS = Counter("whichbin_cache_errors_total", "Redis errors that were tolerated")
PROVIDER_LATENCY = Histogram(
    "whichbin_provider_latency_seconds",
    "Open Food Facts request latency",
    ["status"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 3, 5),
)
SEARCH_LATENCY = Histogram(
    "whichbin_search_latency_seconds",
    "Search handler latency",
    ["cached"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.15, 0.2, 0.5, 1),
)

tracer = trace.get_tracer("which-bin")


@contextmanager
def span(name: str, **attributes: Any) -> Iterator[trace.Span]:
    with tracer.start_as_current_span(name) as s:
        for key, value in attributes.items():
            s.set_attribute(key, value)
        yield s


def init_tracing(settings: Settings) -> None:
    if not settings.otel_exporter_otlp_endpoint:
        return
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create({"service.name": "which-bin-api"}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint)))
    trace.set_tracer_provider(provider)


def init_sentry(settings: Settings) -> None:
    if not settings.sentry_dsn:
        return
    import sentry_sdk

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env,
        traces_sample_rate=0.05,
    )
