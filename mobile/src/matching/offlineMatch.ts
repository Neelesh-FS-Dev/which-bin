import { normalise } from "./normalise";

export interface CachedItem {
  id: string;
  name: string;
  material: string;
  aliases: string[];
}

export type OfflineMatch =
  | { status: "match"; itemId: string }
  | { status: "candidates"; itemIds: string[] }
  | { status: "unknown" };

// Exact alias matching only, with no fuzzy scoring. Offline, a typo must not produce a guess.
// Ambiguous aliases (for example "foil") return every candidate, as the server does.
export function offlineMatch(query: string, items: CachedItem[]): OfflineMatch {
  const q = normalise(query);
  if (!q) return { status: "unknown" };
  const ids = [...new Set(items.filter((i) => i.aliases.includes(q)).map((i) => i.id))].sort();
  if (ids.length === 1) return { status: "match", itemId: ids[0] as string };
  if (ids.length > 1) return { status: "candidates", itemIds: ids };
  return { status: "unknown" };
}
