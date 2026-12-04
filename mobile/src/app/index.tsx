import { useCallback, useState } from "react";
import { Pressable, View } from "react-native";
import { Link, router, useFocusEffect } from "expo-router";

import { AppText } from "../components/AppText";
import { Screen } from "../components/Screen";
import { StateView } from "../components/StateView";
import type { Region } from "../api/types";
import { listRecent, type RecentEntry } from "../storage/db";
import { cachedRegions, selectedRegionId, syncCatalogue } from "../lib/session";
import { useTheme } from "../theme/theme";

export default function Home() {
  const theme = useTheme();
  const [regionId, setRegionId] = useState<string | null | undefined>(undefined);
  const [region, setRegion] = useState<Region | null>(null);
  const [recent, setRecent] = useState<RecentEntry[]>([]);

  useFocusEffect(
    useCallback(() => {
      let active = true;
      (async () => {
        const id = await selectedRegionId();
        if (!active) return;
        if (!id) {
          router.replace("/onboarding");
          return;
        }
        setRegionId(id);
        setRecent(await listRecent(id));
        setRegion((await cachedRegions()).find((r) => r.id === id) ?? null);
        void syncCatalogue(id);
      })();
      return () => {
        active = false;
      };
    }, []),
  );

  if (regionId === undefined) return <StateView kind="loading" title="Loading" />;
  if (!regionId) return null;

  return (
    <Screen>
      <View style={{ gap: theme.spacing[2] }}>
        <AppText variant="display" accessibilityRole="header">
          Which bin?
        </AppText>
        <AppText muted>
          Checking for {region?.name ?? regionId}. Answers come from rules a reviewer has approved, and each one shows its source.
        </AppText>
      </View>

      <Link href="/search" asChild>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Search for an item"
          style={{
            minHeight: theme.minTouch,
            justifyContent: "center",
            padding: theme.spacing[4],
            borderRadius: theme.radius.md,
            backgroundColor: theme.colors.primary,
          }}
        >
          <AppText variant="bodyStrong" style={{ color: theme.colors.onPrimary }}>
            Search for an item
          </AppText>
        </Pressable>
      </Link>

      <Link href="/scan" asChild>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Scan a barcode"
          style={{
            minHeight: theme.minTouch,
            justifyContent: "center",
            padding: theme.spacing[4],
            borderRadius: theme.radius.md,
            borderWidth: 1,
            borderColor: theme.colors.border,
          }}
        >
          <AppText variant="bodyStrong">Scan a barcode</AppText>
        </Pressable>
      </Link>

      <View style={{ gap: theme.spacing[2] }}>
        <AppText variant="title" accessibilityRole="header">
          Recent
        </AppText>
        {recent.length === 0 ? (
          <AppText muted>Nothing yet. Your last searches appear here, so you can see them again offline.</AppText>
        ) : (
          recent.map((entry, i) => (
            <Pressable
              key={`${entry.query}-${i}`}
              accessibilityRole="button"
              accessibilityLabel={`Search again: ${entry.query}`}
              onPress={() => router.push(`/search?q=${encodeURIComponent(entry.query)}`)}
              style={{ minHeight: theme.minTouch, justifyContent: "center" }}
            >
              <AppText>{entry.query}</AppText>
            </Pressable>
          ))
        )}
      </View>

      <View style={{ flexDirection: "row", gap: theme.spacing[5] }}>
        <Link href="/area" accessibilityRole="link">
          <AppText variant="bodyStrong" style={{ color: theme.colors.primary }}>
            Change your area
          </AppText>
        </Link>
        <Link href="/settings" accessibilityRole="link">
          <AppText variant="bodyStrong" style={{ color: theme.colors.primary }}>
            Settings
          </AppText>
        </Link>
      </View>
    </Screen>
  );
}
