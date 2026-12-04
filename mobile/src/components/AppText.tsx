import { Text, type TextProps, type TextStyle } from "react-native";

import { tokens } from "../theme/tokens";
import { useTheme } from "../theme/theme";

type Variant = keyof typeof tokens.typography.scale;

// The only Text component screens use. It applies the type scale, caps dynamic type at 2.0x, and uses theme text colour.
export function AppText({
  variant = "body",
  muted = false,
  style,
  ...rest
}: TextProps & { variant?: Variant; muted?: boolean }) {
  const theme = useTheme();
  const s = theme.type[variant];
  const textStyle: TextStyle = {
    fontSize: s.size,
    lineHeight: s.lineHeight,
    fontWeight: s.weight as TextStyle["fontWeight"],
    color: muted ? theme.colors.textMuted : theme.colors.text,
  };
  return <Text maxFontSizeMultiplier={theme.maxFontSizeMultiplier} style={[textStyle, style]} {...rest} />;
}
