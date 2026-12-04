import { useEffect, useState } from "react";
import { Linking, Pressable } from "react-native";
import { router, useLocalSearchParams } from "expo-router";

import { AppText } from "../components/AppText";
import { Screen } from "../components/Screen";
import { StateView } from "../components/StateView";
import type { Region } from "../api/types";
import { cachedRegions } from "../lib/session";
import { useTheme } from "../theme/theme";

// Shown when we have no answer. Says why, and gives the next steps rather than a guess.
export default function Unknown() {
  const theme = useTheme();
  const { query, regionId, reason } = useLocalSearchParams<{ query?: string; regionId?: string; reason?: string }>();
  const [region, setRegion] = useState<Region | null>(null);

  useEffect(() => {
    void cachedRegions().then((all) => setRegion(all.find((r) => r.id === regionId) ?? null));
  }, [regionId]);

  const noRule = reason === "item_known_no_rule";
  const councilSite = region?.sources[0]?.url;

  return (
    <Screen>
      <StateView
        kind="unknown"
        title={noRule ? "We know this item, but not your bin yet" : `We don't know "${query ?? "that"}" yet`}
        body={
          noRule
            ? "We haven't approved a rule for it in your area. Your council's website may already say."
            : "Try a simpler word, such as the item's main material. We don't guess, so we won't show a bin for something unclear."
        }
      />
      {councilSite ? (
        <Pressable
          accessibilityRole="link"
          onPress={() => Linking.openURL(councilSite)}
          style={{ minHeight: theme.minTouch, justifyContent: "center", padding: theme.spacing[3], borderRadius: theme.radius.md, borderWidth: 1, borderColor: theme.colors.border }}
        >
          <AppText variant="bodyStrong">Check {region?.name ?? "your council"}’s website</AppText>
        </Pressable>
      ) : null}
      <Pressable
        accessibilityRole="button"
        onPress={() => router.push({ pathname: "/report", params: { regionId: regionId ?? "", query: query ?? "", kind: "unknown_item" } })}
        style={{ minHeight: theme.minTouch, justifyContent: "center", padding: theme.spacing[3], borderRadius: theme.radius.md, backgroundColor: theme.colors.primary }}
      >
        <AppText variant="bodyStrong" style={{ color: theme.colors.onPrimary }}>
          Tell us about this item
        </AppText>
      </Pressable>
    </Screen>
  );
}
