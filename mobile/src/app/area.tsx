import { useEffect, useState } from "react";
import { Pressable } from "react-native";
import { router } from "expo-router";

import { AppText } from "../components/AppText";
import { Screen } from "../components/Screen";
import { StateView } from "../components/StateView";
import type { Region } from "../api/types";
import { chooseRegion, regionsCached, selectedRegionId, syncCatalogue } from "../lib/session";
import { useTheme } from "../theme/theme";

// Coverage is shown plainly, so users know which areas have rules and which don't.
export default function Area() {
  const theme = useTheme();
  const [regions, setRegions] = useState<Region[] | null>(null);
  const [current, setCurrent] = useState<string | null>(null);

  useEffect(() => {
    void regionsCached().then(setRegions);
    void selectedRegionId().then(setCurrent);
  }, []);

  async function choose(r: Region) {
    await chooseRegion(r.id);
    await syncCatalogue(r.id);
    router.replace("/");
  }

  if (!regions) return <StateView kind="loading" title="Loading areas" />;

  return (
    <Screen>
      {regions.map((r) => {
        const selected = r.id === current;
        return (
          <Pressable
            key={r.id}
            accessibilityRole="button"
            accessibilityState={{ selected }}
            accessibilityLabel={`${r.name}${selected ? ", your area" : ""}`}
            onPress={() => choose(r)}
            style={{ minHeight: theme.minTouch, padding: theme.spacing[3], borderRadius: theme.radius.md, borderWidth: 2, borderColor: selected ? theme.colors.primary : theme.colors.border, gap: theme.spacing[1] }}
          >
            <AppText variant="bodyStrong">{selected ? `${r.name} (your area)` : r.name}</AppText>
            <AppText variant="caption" muted>
              Covers {r.postcode_districts.join(", ")}
            </AppText>
            {r.coverage_note ? <AppText variant="caption" muted>{r.coverage_note}</AppText> : null}
          </Pressable>
        );
      })}
      <AppText variant="caption" muted>
        Not on the list? We’re adding councils one at a time. Your area’s bins aren’t covered yet, and we won’t guess.
      </AppText>
    </Screen>
  );
}
