import { useEffect, useState } from "react";
import { Image, Linking, Pressable, View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";

import { ApiError, NetworkError, product as productApi } from "../../api/client";
import type { ProductResponse, SearchResult } from "../../api/types";
import { AppText } from "../../components/AppText";
import { BinBadge } from "../../components/BinBadge";
import { Screen } from "../../components/Screen";
import { SourceFooter } from "../../components/SourceFooter";
import { StateView } from "../../components/StateView";
import { addRecent } from "../../storage/db";
import { deviceId, selectedRegionId } from "../../lib/session";
import { useTheme } from "../../theme/theme";

type Phase =
  | { kind: "loading" }
  | { kind: "done"; data: ProductResponse; regionId: string }
  | { kind: "error"; message: string };

export default function ProductScreen() {
  const theme = useTheme();
  const { barcode } = useLocalSearchParams<{ barcode: string }>();
  const [phase, setPhase] = useState<Phase>({ kind: "loading" });

  useEffect(() => {
    let active = true;
    (async () => {
      const regionId = await selectedRegionId();
      if (!regionId) {
        router.replace("/onboarding");
        return;
      }
      try {
        const data = await productApi(barcode, regionId, await deviceId());
        if (active) setPhase({ kind: "done", data, regionId });
      } catch (err) {
        if (!active) return;
        const offline = err instanceof NetworkError;
        setPhase({
          kind: "error",
          message:
            offline || (err instanceof ApiError && err.status >= 500)
              ? "Looking up a barcode needs a connection. Try again when you're online."
              : "We couldn't look up that barcode.",
        });
      }
    })();
    return () => {
      active = false;
    };
  }, [barcode]);

  if (phase.kind === "loading") return <StateView kind="loading" title="Looking up the barcode" />;
  if (phase.kind === "error") return <StateView kind="error" title="Lookup failed" body={phase.message} actionLabel="Scan again" onAction={() => router.replace("/scan")} />;

  const { data, regionId } = phase;
  if (data.status === "not_found" || (!data.result && data.candidates.length === 0)) {
    return (
      <StateView
        kind="no_match"
        title="We couldn't find this product"
        body={`No product was found for barcode ${data.barcode}. You can search by its name instead.`}
        actionLabel="Search by name"
        onAction={() => router.replace("/search")}
      />
    );
  }

  return (
    <Screen>
      {data.product ? (
        <View style={{ gap: theme.spacing[2] }}>
          <AppText variant="title" accessibilityRole="header">
            {data.product.name}
          </AppText>
          {data.product.brand ? <AppText muted>{data.product.brand}</AppText> : null}
          {data.product.image_url ? (
            <Image
              source={{ uri: data.product.image_url }}
              accessibilityLabel={`Photo of ${data.product.name}`}
              style={{ width: 120, height: 120, borderRadius: theme.radius.sm, backgroundColor: theme.colors.surface }}
              resizeMode="contain"
            />
          ) : null}
          <AppText variant="caption" muted>
            We matched this product by its name. If it’s wrong, choose another item below.
          </AppText>
        </View>
      ) : null}

      {data.status === "found" && data.result ? (
        <Bin result={data.result} regionId={regionId} />
      ) : (
        <View style={{ gap: theme.spacing[2] }}>
          <AppText variant="bodyStrong">Which item is it?</AppText>
          {data.candidates.map((c) => (
            <Pressable
              key={c.item.id}
              accessibilityRole="button"
              accessibilityLabel={`Choose ${c.item.name}`}
              onPress={() => router.push(`/result/${regionId}/${c.item.id}`)}
              style={{ minHeight: theme.minTouch, justifyContent: "center", padding: theme.spacing[3], borderRadius: theme.radius.md, borderWidth: 1, borderColor: theme.colors.border }}
            >
              <AppText variant="bodyStrong">{c.item.name}</AppText>
              <AppText variant="caption" muted>
                {c.rule ? c.rule.bin_label : "No approved rule yet"}
              </AppText>
            </Pressable>
          ))}
        </View>
      )}

      <AppText variant="caption" muted>
        {data.attribution}
      </AppText>
      <Pressable accessibilityRole="link" onPress={() => Linking.openURL(`https://world.openfoodfacts.org/product/${encodeURIComponent(data.barcode)}`)} style={{ minHeight: theme.minTouch, justifyContent: "center" }}>
        <AppText variant="caption" style={{ color: theme.colors.primary }}>
          Open Food Facts
        </AppText>
      </Pressable>
    </Screen>
  );
}

function Bin({ result, regionId }: { result: SearchResult; regionId: string }) {
  const theme = useTheme();
  const rule = result.rule;
  useEffect(() => {
    void addRecent({ regionId, query: result.item.name, itemId: result.item.id, ruleId: rule?.rule_id ?? null, ruleVersion: rule?.version ?? null });
  }, [regionId, result, rule]);
  if (!rule) {
    return (
      <StateView
        kind="unknown"
        title={result.item.name}
        body="We know this item, but we don't have an approved bin rule for your council yet."
        actionLabel="Tell us about it"
        onAction={() => router.push({ pathname: "/report", params: { regionId, itemId: result.item.id, kind: "unknown_item" } })}
      />
    );
  }
  return (
    <View style={{ gap: theme.spacing[3] }}>
      <AppText variant="headline" accessibilityRole="header">
        {result.item.name}
      </AppText>
      <BinBadge category={rule.bin_category} label={rule.bin_label} icon={rule.icon} large />
      <Pressable
        accessibilityRole="button"
        onPress={() => router.push(`/result/${regionId}/${result.item.id}`)}
        style={{ minHeight: theme.minTouch, justifyContent: "center" }}
      >
        <AppText variant="bodyStrong" style={{ color: theme.colors.primary }}>
          How to prepare it
        </AppText>
      </Pressable>
      <SourceFooter source={rule.source} verifiedOn={rule.verified_on} confidence={rule.confidence} />
    </View>
  );
}
