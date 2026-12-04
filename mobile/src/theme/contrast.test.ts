import { readFileSync } from "node:fs";
import { resolve } from "node:path";

// WCAG 2.x contrast. Text needs 4.5:1; UI boundaries and focus rings need 3:1.
const tokens = JSON.parse(readFileSync(resolve(__dirname, "../../../design/tokens.json"), "utf8"));

function luminance(hex: string): number {
  const h = hex.replace("#", "");
  const [r, g, b] = [0, 2, 4].map((i) => {
    const c = parseInt(h.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * (r ?? 0) + 0.7152 * (g ?? 0) + 0.0722 * (b ?? 0);
}

function ratio(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}

const TEXT_PAIRS: [string, string, string][] = [];
for (const mode of ["light", "dark"] as const) {
  const c = tokens.color[mode];
  TEXT_PAIRS.push(
    [`${mode} text/background`, c.text, c.background],
    [`${mode} text/surface`, c.text, c.surface],
    [`${mode} textMuted/background`, c.textMuted, c.background],
    [`${mode} textMuted/surface`, c.textMuted, c.surface],
    [`${mode} onPrimary/primary`, c.onPrimary, c.primary],
    [`${mode} primary/background`, c.primary, c.background],
    [`${mode} onDanger/danger`, c.onDanger, c.danger],
    [`${mode} danger/background`, c.danger, c.background],
    [`${mode} warningText/warningSurface`, c.warningText, c.warningSurface],
  );
  for (const [name, bin] of Object.entries<any>(tokens.color.bin)) {
    TEXT_PAIRS.push([`${mode} bin ${name}`, bin[mode].text, bin[mode].fill]);
  }
}

const UI_PAIRS: [string, string, string][] = [];
for (const mode of ["light", "dark"] as const) {
  const c = tokens.color[mode];
  UI_PAIRS.push([`${mode} border/background`, c.border, c.background], [`${mode} focusRing/background`, c.focusRing, c.background]);
}

describe("design tokens meet WCAG AA", () => {
  it.each(TEXT_PAIRS)("text: %s is at least 4.5:1", (_name, fg, bg) => {
    expect(ratio(fg, bg)).toBeGreaterThanOrEqual(4.5);
  });
  it.each(UI_PAIRS)("UI: %s is at least 3:1", (_name, fg, bg) => {
    expect(ratio(fg, bg)).toBeGreaterThanOrEqual(3);
  });
});

describe("touch and type settings", () => {
  it("keeps the 44pt minimum touch target and the 2.0x dynamic type cap", () => {
    expect(tokens.size.minTouchTarget).toBe(44);
    expect(tokens.typography.dynamicType.maxFontSizeMultiplier).toBe(2.0);
  });
});
