import { useColorScheme } from "react-native";

import { tokens, type BinCategory, type Mode } from "./tokens";

// Every colour comes from design/tokens.json, which is checked for WCAG contrast in contrast.test.ts.
export function useTheme() {
  const mode: Mode = useColorScheme() === "dark" ? "dark" : "light";
  return {
    mode,
    colors: tokens.color[mode],
    bin: (category: BinCategory) => tokens.color.bin[category][mode],
    spacing: tokens.spacing,
    radius: tokens.radius,
    type: tokens.typography.scale,
    maxFontSizeMultiplier: tokens.typography.dynamicType.maxFontSizeMultiplier,
    minTouch: tokens.size.minTouchTarget,
  };
}

export type Theme = ReturnType<typeof useTheme>;
