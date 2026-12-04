import * as Crypto from "expo-crypto";

import { fetchCatalogue, listRegions } from "../api/client";
import type { Region, RegionCatalogue } from "../api/types";
import { getKv, loadCatalogue, saveCatalogue, setKv } from "../storage/db";

// Random per-install ID. Sent as X-Device-Id for rate limits and report de-duplication. Not linked to an account.
export async function deviceId(): Promise<string> {
  const existing = await getKv("device_id");
  if (existing) return existing;
  const fresh = Crypto.randomUUID();
  await setKv("device_id", fresh);
  return fresh;
}

export async function selectedRegionId(): Promise<string | null> {
  return getKv("region_id");
}

export async function chooseRegion(regionId: string): Promise<void> {
  await setKv("region_id", regionId);
}

// Regions are cached so the app can still show the council name and its source links offline.
export async function regionsCached(): Promise<Region[]> {
  try {
    const regions = await listRegions();
    await setKv("regions", JSON.stringify(regions));
    return regions;
  } catch {
    const raw = await getKv("regions");
    return raw ? (JSON.parse(raw) as Region[]) : [];
  }
}

export async function cachedRegions(): Promise<Region[]> {
  const raw = await getKv("regions");
  return raw ? (JSON.parse(raw) as Region[]) : [];
}

// Downloads the region catalogue if it changed. Returns the cached copy when offline.
export async function syncCatalogue(regionId: string): Promise<RegionCatalogue | null> {
  const cached = await loadCatalogue(regionId);
  try {
    const result = await fetchCatalogue(regionId, cached?.etag ?? null);
    if (!result.modified) return cached?.data ?? null;
    await saveCatalogue(regionId, result.etag, result.data);
    return result.data;
  } catch {
    return cached?.data ?? null;
  }
}
