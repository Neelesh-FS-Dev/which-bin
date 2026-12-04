// Hand-written mirror of openapi/contract.yaml for the parts the app uses.
// Keep in step with the contract; `npm run typecheck` catches the places that drift.

export type BinCategory =
  | "recycling"
  | "general_waste"
  | "food_waste"
  | "garden_waste"
  | "special_drop_off"
  | "not_accepted";

export type Confidence = "high" | "medium" | "low";

export interface Source {
  name: string;
  url: string;
  source_type: string;
  licence: string;
}

export interface RuleView {
  rule_id: string;
  version: number;
  region_id: string;
  item_id: string;
  bin_category: BinCategory;
  bin_label: string;
  icon: string;
  preparation_steps: string[];
  basis: "explicit" | "implied";
  notes: string | null;
  source: Source;
  source_excerpt: string;
  verified_on: string;
  confidence: Confidence;
  status: "approved" | "retired";
}

export interface CatalogueItem {
  id: string;
  name: string;
  material: string;
  aliases: string[];
}

export interface RegionCatalogue {
  region_id: string;
  rules_revision: number;
  generated_at: string;
  items: CatalogueItem[];
  rules: RuleView[];
}

export interface UnknownNextStep {
  action: "search_council_site" | "contact_council" | "report_item";
  label: string;
  url: string | null;
}

export interface UnknownInfo {
  reason: "no_item_match" | "item_known_no_rule";
  searched: string;
  region_id: string | null;
  next_steps: UnknownNextStep[];
}

export interface MatchInfo {
  method: "exact" | "synonym" | "ambiguous_alias" | "fuzzy" | "product_name";
  score: number;
  matched_alias: string | null;
}

export interface ItemSummary {
  id: string;
  name: string;
  material: string;
}

export interface SearchResult {
  item: ItemSummary;
  match: MatchInfo;
  rule: RuleView | null;
}

export interface SearchGroup {
  bin_category: BinCategory;
  label: string;
  results: SearchResult[];
}

export interface SearchResponse {
  query: string;
  region_id: string;
  status: "match" | "candidates" | "unknown";
  groups: SearchGroup[];
  candidates: SearchResult[];
  unknown: UnknownInfo | null;
  as_of: string;
  cache: { hit: boolean; stored_at: string | null };
}

export interface BinDefinition {
  category: BinCategory;
  label: string;
  icon: string;
  colour_name: string | null;
}

export interface Region {
  id: string;
  name: string;
  country: "GB";
  postcode_districts: string[];
  coverage_note: string | null;
  bins: BinDefinition[];
  bin_notes: Record<string, { text: string; source_excerpt: string }[]>;
  sources: Source[];
}

export interface ProductResponse {
  status: "found" | "ambiguous" | "not_found";
  barcode: string;
  product: { name: string; brand: string | null; image_url: string | null; fetched_at: string } | null;
  candidates: SearchResult[];
  result: SearchResult | null;
  unknown: UnknownInfo | null;
  attribution: string;
}

export interface Challenge {
  challenge_id: string;
  nonce: string;
  difficulty_bits: number;
  expires_at: string;
}

export interface ReportReceipt {
  id: string;
  status: "received";
  message: string;
}

export interface Problem {
  type: string;
  title: string;
  status: number;
  detail: string | null;
  request_id: string;
}
