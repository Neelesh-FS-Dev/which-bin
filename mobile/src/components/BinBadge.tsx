import { View } from "react-native";
import { MaterialCommunityIcons } from "@expo/vector-icons";

import { useTheme } from "../theme/theme";
import type { BinCategory } from "../theme/tokens";
import { AppText } from "./AppText";

// Icon names from the rules files mapped to Material Community Icons (checked to exist in the installed set).
const ICONS: Record<string, React.ComponentProps<typeof MaterialCommunityIcons>["name"]> = {
  recycle: "recycle",
  trash: "trash-can-outline",
  leaf: "leaf",
  tree: "tree",
  pin: "map-marker",
  ban: "cancel",
};

// Colour is never the only cue: every badge has an icon and a text label.
export function BinBadge({
  category,
  label,
  icon,
  large = false,
}: {
  category: BinCategory;
  label: string;
  icon: string;
  large?: boolean;
}) {
  const theme = useTheme();
  const palette = theme.bin(category);
  const glyph = ICONS[icon] ?? "help-circle-outline";
  return (
    <View
      accessible
      accessibilityRole="text"
      accessibilityLabel={`Bin: ${label}`}
      style={{
        flexDirection: "row",
        alignItems: "center",
        alignSelf: "flex-start",
        backgroundColor: palette.fill,
        borderRadius: theme.radius.pill,
        paddingVertical: theme.spacing[2],
        paddingHorizontal: theme.spacing[3],
        minHeight: theme.minTouch,
        gap: theme.spacing[2],
      }}
    >
      <MaterialCommunityIcons name={glyph} size={large ? 32 : 20} color={palette.text} />
      <AppText variant={large ? "title" : "bodyStrong"} style={{ color: palette.text }}>
        {label}
      </AppText>
    </View>
  );
}
