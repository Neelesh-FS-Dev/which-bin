import { useEffect, useState } from "react";
import { Pressable, View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";

import type { CatalogueItem, RegionCatalogue, RuleView } from "../../../api/types";
import { AppText } from "../../../components/AppText";
import { BinBadge } from "../../../components/BinBadge";
import { Screen } from "../../../components/Screen";
import { SourceFooter } from "../../../components/SourceFooter";
import { StateView } from "../../../components/StateView";
import { loadCatalogue } from "../../../storage/db";
import { useTheme } from "../../../theme/theme";

// Reads the cached catalogue so the result works offline. Every answer shows its source, date and confidence.
export default function ResultScreen() {
  const theme = useTheme();
  const { regionId, itemId } = useLocalSearchParams<{ regionId: string; itemId: string }>();
  const [state, setState] = useState<{ cat: RegionCatalogue | null; loaded: boolean }>({ cat: null, loaded: false });

  useEffect(() => {
    void loadCatalogue(regionId).then((c) => setState({ cat: c?.data ?? null, loaded: true }));
  }, [regionId]);

  if (!state.loaded) return <StateView kind="loading" title="Loading" />;
  const item: CatalogueItem | undefined = state.cat?.items.find((i) => i.id === itemId);
  const rule: RuleView | undefined = state.cat?.rules.find((r) => r.item_id === itemId);

  if (!item || !rule) {
    return (
      <StateView
        kind="unknown"
        title="No approved bin rule yet"
        body="We don't have a checked rule for this item in your area. You can tell us, and a reviewer will look at it."
        actionLabel="Tell us about it"
        onAction={() => router.push({ pathname: "/report", params: { regionId, itemId, kind: "unknown_item" } })}
      />
    );
  }

  return (
    <Screen>
      <AppText variant="display" accessibilityRole="header">
        {item.name}
      </AppText>
      <BinBadge category={rule.bin_category} label={rule.bin_label} icon={rule.icon} large />

      {rule.preparation_steps.length > 0 ? (
        <View style={{ gap: theme.spacing[2] }}>
          <AppText variant="title" accessibilityRole="header">
            Before you put it in
          </AppText>
          {rule.preparation_steps.map((step, i) => (
            <AppText key={`${i}-${step}`}>{`${i + 1}. ${step}`}</AppText>
          ))}
        </View>
      ) : null}

      {rule.notes ? <AppText muted>{rule.notes}</AppText> : null}

      <View style={{ gap: theme.spacing[1] }}>
        <AppText variant="caption" muted>
          From the council’s guidance:
        </AppText>
        <AppText variant="caption" muted>
          “{rule.source_excerpt}”
        </AppText>
      </View>

      <SourceFooter source={rule.source} verifiedOn={rule.verified_on} confidence={rule.confidence} />

      <Pressable
        accessibilityRole="button"
        onPress={() => router.push({ pathname: "/report", params: { regionId, itemId, ruleId: rule.rule_id, version: String(rule.version), kind: "incorrect_result" } })}
        style={{ minHeight: theme.minTouch, justifyContent: "center" }}
      >
        <AppText variant="bodyStrong" style={{ color: theme.colors.primary }}>
          Something wrong? Report it
        </AppText>
      </Pressable>
    </Screen>
  );
}
