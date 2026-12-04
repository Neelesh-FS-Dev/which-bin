import { offlineMatch } from "../matching/offlineMatch";
import { normalise } from "../matching/normalise";
import type { RegionCatalogue, SearchGroup, SearchResponse, SearchResult } from "../api/types";

// Builds the same SearchResponse shape as the server, from the cached catalogue.
// Only exact aliases match offline. Fuzzy matching is not run, so a typo returns unknown.
export function offlineSearch(catalogue: RegionCatalogue, query: string): SearchResponse {
  const regionId = catalogue.region_id;
  const found = offlineMatch(query, catalogue.items);
  const ids = found.status === "match" ? [found.itemId] : found.status === "candidates" ? found.itemIds : [];
  const alias = normalise(query);

  const results: SearchResult[] = ids.map((id) => {
    const item = catalogue.items.find((i) => i.id === id);
    return {
      item: { id, name: item?.name ?? id, material: item?.material ?? "" },
      match: { method: found.status === "match" ? "exact" : "ambiguous_alias", score: 100, matched_alias: alias },
      rule: catalogue.rules.find((r) => r.item_id === id) ?? null,
    };
  });

  const withRule = results.filter((r) => r.rule !== null);
  const groupMap = new Map<string, SearchGroup>();
  for (const r of withRule) {
    const rule = r.rule;
    if (!rule) continue;
    const group = groupMap.get(rule.bin_category) ?? {
      bin_category: rule.bin_category,
      label: rule.bin_label,
      results: [],
    };
    group.results.push(r);
    groupMap.set(rule.bin_category, group);
  }

  let status: SearchResponse["status"] = found.status === "match" ? "match" : found.status === "candidates" ? "candidates" : "unknown";
  if (status === "match" && results.length === 1 && !results[0]?.rule) status = "unknown";

  const reason = status === "unknown" && results.length > 0 ? "item_known_no_rule" : "no_item_match";
  return {
    query,
    region_id: regionId,
    status,
    groups: [...groupMap.values()],
    candidates: status === "candidates" ? results : [],
    unknown:
      status === "unknown"
        ? {
            reason,
            searched: query,
            region_id: regionId,
            next_steps: [{ action: "report_item", label: "Tell us about this item", url: null }],
          }
        : null,
    as_of: catalogue.generated_at,
    cache: { hit: true, stored_at: null },
  };
}
