import * as SQLite from "expo-sqlite";

import type { RegionCatalogue } from "../api/types";

// Local cache only. Nothing here is personal: the chosen council, cached rules, and recent queries.
// Recent queries are capped, and clearAllLocalData() removes everything.

const RECENT_LIMIT = 20;

let opened: Promise<SQLite.SQLiteDatabase> | undefined;

function database(): Promise<SQLite.SQLiteDatabase> {
  opened ??= SQLite.openDatabaseAsync("whichbin.db").then(async (d) => {
    await d.execAsync(`
      PRAGMA journal_mode = WAL;
      CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS catalogue (
        region_id TEXT PRIMARY KEY, etag TEXT NOT NULL, payload TEXT NOT NULL, fetched_at TEXT NOT NULL
      );
      CREATE TABLE IF NOT EXISTS recent (
        id INTEGER PRIMARY KEY AUTOINCREMENT, region_id TEXT NOT NULL, query TEXT NOT NULL,
        item_id TEXT, rule_id TEXT, rule_version INTEGER, at TEXT NOT NULL
      );
    `);
    return d;
  });
  return opened;
}

export async function getKv(key: string): Promise<string | null> {
  const row = await (await database()).getFirstAsync<{ value: string }>("SELECT value FROM kv WHERE key = ?", [key]);
  return row?.value ?? null;
}

export async function setKv(key: string, value: string): Promise<void> {
  await (await database()).runAsync(
    "INSERT INTO kv (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
    [key, value],
  );
}

export async function loadCatalogue(regionId: string): Promise<{ etag: string; data: RegionCatalogue } | null> {
  const row = await (await database()).getFirstAsync<{ etag: string; payload: string }>(
    "SELECT etag, payload FROM catalogue WHERE region_id = ?",
    [regionId],
  );
  return row ? { etag: row.etag, data: JSON.parse(row.payload) as RegionCatalogue } : null;
}

export async function saveCatalogue(regionId: string, etag: string, data: RegionCatalogue): Promise<void> {
  await (await database()).runAsync(
    "INSERT INTO catalogue (region_id, etag, payload, fetched_at) VALUES (?, ?, ?, ?) " +
      "ON CONFLICT(region_id) DO UPDATE SET etag = excluded.etag, payload = excluded.payload, fetched_at = excluded.fetched_at",
    [regionId, etag, JSON.stringify(data), new Date().toISOString()],
  );
}

export interface RecentEntry {
  regionId: string;
  query: string;
  itemId: string | null;
  ruleId: string | null;
  ruleVersion: number | null;
}

export async function addRecent(entry: RecentEntry): Promise<void> {
  const d = await database();
  await d.runAsync(
    "INSERT INTO recent (region_id, query, item_id, rule_id, rule_version, at) VALUES (?, ?, ?, ?, ?, ?)",
    [entry.regionId, entry.query, entry.itemId, entry.ruleId, entry.ruleVersion, new Date().toISOString()],
  );
  await d.runAsync(
    "DELETE FROM recent WHERE id NOT IN (SELECT id FROM recent ORDER BY id DESC LIMIT ?)",
    [RECENT_LIMIT],
  );
}

export async function listRecent(regionId: string): Promise<RecentEntry[]> {
  const rows = await (await database()).getAllAsync<{
    region_id: string;
    query: string;
    item_id: string | null;
    rule_id: string | null;
    rule_version: number | null;
  }>("SELECT region_id, query, item_id, rule_id, rule_version FROM recent WHERE region_id = ? ORDER BY id DESC LIMIT 10", [
    regionId,
  ]);
  return rows.map((r) => ({
    regionId: r.region_id,
    query: r.query,
    itemId: r.item_id,
    ruleId: r.rule_id,
    ruleVersion: r.rule_version,
  }));
}

export async function clearAllLocalData(): Promise<void> {
  const d = await database();
  await d.execAsync("DELETE FROM kv; DELETE FROM catalogue; DELETE FROM recent;");
}
