import { offlineSearch } from "./offlineSearch";
import type { RegionCatalogue, RuleView } from "../api/types";

const rule = (item_id: string, bin_category: RuleView["bin_category"], bin_label: string): RuleView => ({
  rule_id: `guildford:${item_id}`, version: 1, region_id: "guildford", item_id, bin_category, bin_label,
  icon: "recycle", preparation_steps: [], basis: "explicit", notes: null,
  source: { name: "Council", url: "https://guildford.gov.uk", source_type: "official_council_dataset", licence: "unverified" },
  source_excerpt: "excerpt", verified_on: "2026-12-04", confidence: "high", status: "approved",
});

const catalogue: RegionCatalogue = {
  region_id: "guildford", rules_revision: 3, generated_at: "2026-12-04T00:00:00Z",
  items: [
    { id: "metal-can", name: "Metal can", material: "metal", aliases: ["tin"] },
    { id: "cooking-oil", name: "Cooking oil", material: "liquid", aliases: ["cooking oil"] },
  ],
  rules: [rule("metal-can", "recycling", "Green recycling bin")],
};

describe("offlineSearch", () => {
  it("returns a match grouped by bin category, with the rule attached", () => {
    const res = offlineSearch(catalogue, "tin");
    expect(res.status).toBe("match");
    expect(res.groups[0]?.bin_category).toBe("recycling");
    expect(res.groups[0]?.results[0]?.rule?.bin_label).toBe("Green recycling bin");
    expect(res.unknown).toBeNull();
  });

  it("reports item_known_no_rule for a known item without an approved rule", () => {
    const res = offlineSearch(catalogue, "cooking oil");
    expect(res.status).toBe("unknown");
    expect(res.unknown?.reason).toBe("item_known_no_rule");
  });

  it("reports no_item_match for an unknown query", () => {
    const res = offlineSearch(catalogue, "xyzzy");
    expect(res.status).toBe("unknown");
    expect(res.unknown?.reason).toBe("no_item_match");
  });
});
