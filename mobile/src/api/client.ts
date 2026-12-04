import type {
  Challenge,
  ProductResponse,
  RegionCatalogue,
  Region,
  ReportReceipt,
  SearchResponse,
  Problem,
} from "./types";

export const API_BASE_URL = process.env.EXPO_PUBLIC_API_URL ?? "http://localhost:8000";
const TIMEOUT_MS = 8000;

// The server answered, with a problem+json body.
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly problem: Problem | null,
  ) {
    super(problem?.title ?? `HTTP ${status}`);
  }
}

// The request never got an answer (offline, DNS, timeout). Callers fall back to the cache.
export class NetworkError extends Error {}

interface Options {
  method?: "GET" | "POST";
  body?: unknown;
  deviceId?: string;
  headers?: Record<string, string>;
}

async function request(path: string, opts: Options = {}): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  const headers: Record<string, string> = { Accept: "application/json", ...opts.headers };
  if (opts.deviceId) headers["X-Device-Id"] = opts.deviceId;
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  try {
    return await fetch(`${API_BASE_URL}${path}`, {
      method: opts.method ?? "GET",
      headers,
      body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
      signal: controller.signal,
    });
  } catch {
    throw new NetworkError("network");
  } finally {
    clearTimeout(timer);
  }
}

async function json<T>(res: Response): Promise<T> {
  if (res.ok) return (await res.json()) as T;
  let problem: Problem | null = null;
  try {
    problem = (await res.json()) as Problem;
  } catch {
    problem = null;
  }
  throw new ApiError(res.status, problem);
}

export function search(q: string, regionId: string, deviceId: string): Promise<SearchResponse> {
  const qs = new URLSearchParams({ q, region_id: regionId, limit: "10" });
  return request(`/v1/search?${qs.toString()}`, { deviceId }).then((r) => json<SearchResponse>(r));
}

export function listRegions(): Promise<Region[]> {
  return request("/v1/regions").then((r) => json<{ regions: Region[] }>(r)).then((b) => b.regions);
}

export type CatalogueResult = { modified: true; etag: string; data: RegionCatalogue } | { modified: false };

// Sends If-None-Match so an unchanged catalogue costs a 304 and no body.
export async function fetchCatalogue(regionId: string, etag: string | null): Promise<CatalogueResult> {
  const res = await request(`/v1/regions/${encodeURIComponent(regionId)}/catalogue`, {
    headers: etag ? { "If-None-Match": etag } : {},
  });
  if (res.status === 304) return { modified: false };
  const data = await json<RegionCatalogue>(res);
  const newEtag = res.headers.get("ETag") ?? "";
  return { modified: true, etag: newEtag, data };
}

export function product(barcode: string, regionId: string, deviceId: string): Promise<ProductResponse> {
  const qs = new URLSearchParams({ region_id: regionId });
  return request(`/v1/products/${encodeURIComponent(barcode)}?${qs.toString()}`, { deviceId }).then((r) =>
    json<ProductResponse>(r),
  );
}

export function createChallenge(deviceId: string): Promise<Challenge> {
  return request("/v1/reports/challenge", { method: "POST", deviceId }).then((r) => json<Challenge>(r));
}

export interface ReportBody {
  kind: "incorrect_result" | "unknown_item" | "other";
  region_id: string;
  query?: string;
  item_id?: string;
  rule_version_id?: string;
  note?: string;
  challenge_id: string;
  solution: string;
}

export function submitReport(body: ReportBody, deviceId: string): Promise<ReportReceipt> {
  return request("/v1/reports", { method: "POST", body, deviceId }).then((r) => json<ReportReceipt>(r));
}
