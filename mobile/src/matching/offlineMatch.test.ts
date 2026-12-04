import { offlineMatch, type CachedItem } from "./offlineMatch";

const items: CachedItem[] = [
  { id: "metal-can", name: "Metal can", material: "metal", aliases: ["tin", "can"] },
  { id: "foil-clean", name: "Clean foil", material: "metal", aliases: ["foil", "aluminium foil"] },
  { id: "crisp-packet", name: "Crisp packet", material: "plastic", aliases: ["foil", "crisp packet"] },
];

describe("offlineMatch", () => {
  it("matches a single exact alias", () => {
    expect(offlineMatch("Tins", items)).toEqual({ status: "match", itemId: "metal-can" });
  });

  it("returns every item that shares an ambiguous alias, never one of them", () => {
    expect(offlineMatch("foil", items)).toEqual({ status: "candidates", itemIds: ["crisp-packet", "foil-clean"] });
  });

  it("does not fuzzy-match a typo, so offline never guesses", () => {
    expect(offlineMatch("alumium foil", items)).toEqual({ status: "unknown" });
  });

  it("does not auto-match a vague word", () => {
    expect(offlineMatch("wrapper", items)).toEqual({ status: "unknown" });
  });

  it("treats an empty query as unknown", () => {
    expect(offlineMatch("   ", items)).toEqual({ status: "unknown" });
  });
});
