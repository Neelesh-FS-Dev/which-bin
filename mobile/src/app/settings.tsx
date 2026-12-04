import { useEffect, useState } from "react";
import { Alert, Linking, Pressable, View } from "react-native";
import { router } from "expo-router";

import { AppText } from "../components/AppText";
import { Screen } from "../components/Screen";
import type { Region } from "../api/types";
import { clearAllLocalData } from "../storage/db";
import { cachedRegions, selectedRegionId } from "../lib/session";
import { useTheme } from "../theme/theme";

export default function Settings() {
  const theme = useTheme();
  const [region, setRegion] = useState<Region | null>(null);

  useEffect(() => {
    void Promise.all([selectedRegionId(), cachedRegions()]).then(([id, all]) => setRegion(all.find((r) => r.id === id) ?? null));
  }, []);

  function confirmDelete() {
    Alert.alert("Delete data on this phone?", "This removes your chosen council, saved rules, recent searches and the random device ID.", [
      { text: "Cancel", style: "cancel" },
      {
        text: "Delete",
        style: "destructive",
        onPress: async () => {
          await clearAllLocalData();
          router.replace("/onboarding");
        },
      },
    ]);
  }

  const row = { minHeight: theme.minTouch, justifyContent: "center" as const, paddingVertical: theme.spacing[2] };

  return (
    <Screen>
      <Section title="Your area">
        <Pressable accessibilityRole="link" onPress={() => router.push("/area")} style={row}>
          <AppText variant="bodyStrong" style={{ color: theme.colors.primary }}>
            {region ? `Change from ${region.name}` : "Choose your council"}
          </AppText>
        </Pressable>
      </Section>

      <Section title="Language">
        <AppText>English (UK)</AppText>
        <AppText variant="caption" muted>More languages are planned. Your device’s text size and contrast settings apply.</AppText>
      </Section>

      <Section title="Accessibility">
        <AppText muted>Text grows with your system setting, up to 200%, and layouts reflow. Bin colours always come with an icon and a label.</AppText>
      </Section>

      <Section title="Data sources">
        {region?.sources.length ? (
          region.sources.map((s) => (
            <Pressable key={s.url} accessibilityRole="link" onPress={() => Linking.openURL(s.url)} style={row}>
              <AppText style={{ color: theme.colors.primary }}>{s.name}</AppText>
            </Pressable>
          ))
        ) : (
          <AppText muted>Choose an area to see its sources.</AppText>
        )}
        <Pressable accessibilityRole="link" onPress={() => Linking.openURL("https://world.openfoodfacts.org/")} style={row}>
          <AppText style={{ color: theme.colors.primary }}>Barcode data: Open Food Facts</AppText>
        </Pressable>
        <Pressable accessibilityRole="link" onPress={() => Linking.openURL("https://opendatacommons.org/licenses/odbl/1.0/")} style={row}>
          <AppText style={{ color: theme.colors.primary }}>Licence: Open Database License (ODbL) 1.0</AppText>
        </Pressable>
      </Section>

      <Section title="Privacy">
        <AppText muted>
          No account. We store your chosen council on this phone. We don’t store your location or postcode. A barcode you scan is sent to look up the product. Reports are stored with a hashed device ID.
        </AppText>
      </Section>

      <Section title="Delete my data">
        <Pressable accessibilityRole="button" onPress={confirmDelete} style={{ ...row, minHeight: theme.minTouch }}>
          <AppText variant="bodyStrong" style={{ color: theme.colors.danger }}>
            Delete data on this phone
          </AppText>
        </Pressable>
      </Section>
    </Screen>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  const theme = useTheme();
  return (
    <View style={{ gap: theme.spacing[2] }}>
      <AppText variant="title" accessibilityRole="header">
        {title}
      </AppText>
      {children}
    </View>
  );
}
