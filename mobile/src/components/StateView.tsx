import { ActivityIndicator, Pressable, View } from "react-native";

import { useTheme } from "../theme/theme";
import { AppText } from "./AppText";

export type StateKind = "loading" | "empty" | "error" | "offline" | "no_match" | "unknown";

// One place for every non-happy state, so each one has a title, a plain explanation and an optional next step.
export function StateView({
  kind,
  title,
  body,
  actionLabel,
  onAction,
}: {
  kind: StateKind;
  title: string;
  body?: string;
  actionLabel?: string;
  onAction?: () => void;
}) {
  const theme = useTheme();
  return (
    <View accessibilityLiveRegion={kind === "loading" ? "none" : "polite"} style={{ padding: theme.spacing[5], gap: theme.spacing[3] }}>
      {kind === "loading" ? <ActivityIndicator accessibilityLabel="Loading" color={theme.colors.primary} /> : null}
      <AppText variant="title" accessibilityRole="header">
        {title}
      </AppText>
      {body ? <AppText muted>{body}</AppText> : null}
      {actionLabel && onAction ? (
        <Pressable
          accessibilityRole="button"
          onPress={onAction}
          style={{
            minHeight: theme.minTouch,
            minWidth: theme.minTouch,
            justifyContent: "center",
            paddingHorizontal: theme.spacing[4],
            borderRadius: theme.radius.md,
            backgroundColor: theme.colors.primary,
            alignSelf: "flex-start",
          }}
        >
          <AppText variant="bodyStrong" style={{ color: theme.colors.onPrimary }}>
            {actionLabel}
          </AppText>
        </Pressable>
      ) : null}
    </View>
  );
}
