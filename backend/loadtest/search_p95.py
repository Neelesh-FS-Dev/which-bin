"""Load test for cached search. Target: p95 under 200 ms.

  python loadtest/search_p95.py --base http://127.0.0.1:8000 --requests 5000 --concurrency 32

Warms the cache first, so the measured requests are cache hits. Prints p50/p95/p99 and the error count.
Exit 1 if p95 is over the target. Run against a staging stack, not production.
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx

QUERIES = ["tin", "can", "foil", "glass", "battery", "paint", "nappies", "carrier bags", "cooking oil", "xyzzy"]


def one(client: httpx.Client, base: str, q: str, device: str) -> tuple[float, int]:
    """One timed request. A transport error (for example a keep-alive connection closed by the server) is retried once;
    the retry's time is included, so the latency numbers stay honest. Returns -1 on a second failure."""
    started = time.perf_counter()
    for attempt in range(2):
        try:
            resp = client.get(f"{base}/v1/search", params={"q": q, "region_id": "guildford"},
                              headers={"X-Device-Id": device})
            return time.perf_counter() - started, resp.status_code
        except httpx.TransportError:
            if attempt == 1:
                return time.perf_counter() - started, -1
    return time.perf_counter() - started, -1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--requests", type=int, default=5000)
    ap.add_argument("--concurrency", type=int, default=32)
    ap.add_argument("--p95-target-ms", type=float, default=200.0)
    args = ap.parse_args()

    device = str(uuid.uuid4())
    with httpx.Client(timeout=5.0) as warm:
        for q in QUERIES:
            warm.get(f"{args.base}/v1/search", params={"q": q, "region_id": "guildford"})

    with httpx.Client(timeout=5.0, limits=httpx.Limits(max_connections=args.concurrency)) as client:
        jobs = [QUERIES[i % len(QUERIES)] for i in range(args.requests)]
        started = time.perf_counter()
        with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            results = list(pool.map(lambda q: one(client, args.base, q, device), jobs))
        wall = time.perf_counter() - started

    latencies = sorted(r[0] * 1000 for r in results)
    errors = sum(1 for r in results if r[1] >= 500 or r[1] == -1)
    throttled = sum(1 for r in results if r[1] == 429)
    p = lambda pct: latencies[min(len(latencies) - 1, int(pct / 100 * len(latencies)))]  # noqa: E731
    print(f"requests={len(results)} wall={wall:.1f}s rps={len(results) / wall:.0f} errors_5xx={errors} "
          f"throttled_429={throttled}")
    print(f"p50={p(50):.1f}ms p95={p(95):.1f}ms p99={p(99):.1f}ms mean={statistics.mean(latencies):.1f}ms")
    ok = p(95) < args.p95_target_ms and errors == 0
    print("PASS" if ok else "FAIL", f"(p95 target {args.p95_target_ms:.0f} ms)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
