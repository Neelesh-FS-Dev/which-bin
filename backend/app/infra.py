"""Redis-backed helpers: TTL caches, fixed-window rate limits, and single-use proof-of-work challenges.

Failure policy: cache and rate-limit errors fail open (the request is served, the error is logged and counted),
because the answer itself comes from Postgres. Challenge storage fails closed (a report is refused).
"""

from __future__ import annotations

import hashlib
import json
import logging
import secrets
from dataclasses import dataclass
from typing import Any

import redis
from redis.exceptions import RedisError

from app.observability import CACHE_ERRORS

log = logging.getLogger("app.infra")


def make_redis(url: str) -> redis.Redis:
    return redis.Redis.from_url(url, decode_responses=True, socket_timeout=0.5, socket_connect_timeout=0.5)


def cache_get(r: redis.Redis, key: str) -> dict[str, Any] | None:
    try:
        raw = r.get(key)
    except RedisError:
        CACHE_ERRORS.inc()
        log.warning("cache get failed", extra={"cache_key": key}, exc_info=True)
        return None
    return json.loads(raw) if raw else None


def cache_set(r: redis.Redis, key: str, value: dict[str, Any], ttl_s: int) -> None:
    try:
        r.set(key, json.dumps(value, separators=(",", ":")), ex=ttl_s)
    except RedisError:
        CACHE_ERRORS.inc()
        log.warning("cache set failed", extra={"cache_key": key}, exc_info=True)


@dataclass(frozen=True)
class RateDecision:
    allowed: bool
    retry_after_s: int


def rate_limit(r: redis.Redis, key: str, limit: int, window_s: int) -> RateDecision:
    """Count one request in the current fixed window. Fails open on Redis errors."""
    try:
        count = r.incr(key)
        if count == 1:
            r.expire(key, window_s)
        if count > limit:
            ttl = r.ttl(key)
            return RateDecision(False, ttl if ttl and ttl > 0 else window_s)
        return RateDecision(True, 0)
    except RedisError:
        CACHE_ERRORS.inc()
        log.warning("rate limit check failed; allowing request", extra={"rate_key": key}, exc_info=True)
        return RateDecision(True, 0)


def _leading_zero_bits(digest: bytes) -> int:
    bits = 0
    for byte in digest:
        if byte == 0:
            bits += 8
            continue
        bits += 8 - byte.bit_length()
        break
    return bits


def verify_pow(nonce: str, solution: str, difficulty_bits: int) -> bool:
    digest = hashlib.sha256(f"{nonce}:{solution}".encode()).digest()
    return _leading_zero_bits(digest) >= difficulty_bits


def issue_challenge(r: redis.Redis, bits: int, ttl_s: int) -> tuple[str, str]:
    challenge_id = secrets.token_urlsafe(12)
    nonce = secrets.token_hex(16)
    r.set(f"challenge:{challenge_id}", json.dumps({"nonce": nonce, "bits": bits}), ex=ttl_s)
    return challenge_id, nonce


def consume_challenge(r: redis.Redis, challenge_id: str) -> dict[str, Any] | None:
    """Single use: GETDEL removes the challenge, so a replayed solution finds nothing."""
    raw = r.getdel(f"challenge:{challenge_id}")
    return json.loads(raw) if raw else None
