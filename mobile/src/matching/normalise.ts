// Port of backend/app/normalise.py. The two must stay identical: see backend/tests/test_normalise_and_matching.py.
// The device uses this only for offline exact matching against the cached catalogue.

const FILLER = new Set([
  "the", "a", "an", "my", "some", "of", "please", "what", "which", "where", "do", "i", "put",
  "go", "in", "to", "should", "bin", "and",
]);
const NO_STRIP = new Set(["glass", "grass", "gas", "swiss", "bus", "plus", "lens", "this", "is", "was", "has", "its"]);

export function singularise(token: string): string {
  if (token.length <= 3 || NO_STRIP.has(token)) return token;
  if (token.endsWith("ies") && token.length > 4) return `${token.slice(0, -3)}y`;
  if (/(sses|xes|ches|shes)$/.test(token)) return token.slice(0, -2);
  if (token.endsWith("ss")) return token;
  if (token.endsWith("s")) return token.slice(0, -1);
  return token;
}

export function normalise(text: string): string {
  const folded = text.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase();
  return folded
    .replace(/[^a-z0-9]+/g, " ")
    .split(" ")
    .filter((t) => t.length > 0 && !FILLER.has(t))
    .map(singularise)
    .join(" ");
}
