import { useEffect, useState } from "react";
import { Pressable, TextInput, View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";

import { ApiError, NetworkError, search as searchApi } from "../api/client";
import type { SearchResponse, SearchResult } from "../api/types";
import { AppText } from "../components/AppText";
import { BinBadge } from "../components/BinBadge";
import { Screen } from "../components/Screen";
import { StateView } from "../components/StateView";
import { addRecent, loadCatalogue } from "../storage/db";
import { offlineSearch } from "../lib/offlineSearch";
import { deviceId, selectedRegionId } from "../lib/session";
import { useTheme } from "../theme/theme";

type Phase =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "done"; response: SearchResponse; offline: boolean }
  | { kind: "error"; message: string };

export default function Search() {
  const theme = useTheme();
  const params = useLocalSearchParams<{ q?: string }>();
  const [text, setText] = useState(params.q ?? "");
  const [regionId, setRegionId] = useState<string | null>(null);
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });

  useEffect(() => {
    void selectedRegionId().then((id) => {
      setRegionId(id);
      if (params.q && id) void run(params.q, id);
    });
    // Run once for the query passed in from Home.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function run(raw: string, region: string) {
    const q = raw.trim();
    if (!q) return;
    setPhase({ kind: "loading" });
    const device = await deviceId();
    try {
      const response = await searchApi(q, region, device);
      setPhase({ kind: "done", response, offline: false });
      await remember(q, region, response);
    } catch (err) {
      if (err instanceof NetworkError || (err instanceof ApiError && err.status >= 500)) {
        const cat = await loadCatalogue(region);
        if (!cat) {
          setPhase({ kind: "error", message: "You're offline and this area hasn't been saved yet. Connect once to download it." });
          return;
        }
        const response = offlineSearch(cat.data, q);
        setPhase({ kind: "done", response, offline: true });
        await remember(q, region, response);
        return;
      }
      setPhase({ kind: "error", message: "We couldn't search just now. Try again in a moment." });
    }
  }

  async function remember(q: string, region: string, response: SearchResponse) {
    const first = response.groups[0]?.results[0] ?? response.candidates[0];
    await addRecent({
      regionId: region,
      query: q,
      itemId: first?.item.id ?? null,
      ruleId: first?.rule?.rule_id ?? null,
      ruleVersion: first?.rule?.version ?? null,
    });
  }

  return (
    <Screen>
      <TextInput
        accessibilityLabel="Search for an item, for example foil or tin"
        placeholder="For example: foil, tin, batteries"
        value={text}
        onChangeText={setText}
        onSubmitEditing={() => regionId && run(text, regionId)}
        returnKeyType="search"
        autoFocus={!params.q}
        autoCorrect={false}
        maxLength={100}
        style={{ minHeight: theme.minTouch, borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.sm, paddingHorizontal: theme.spacing[3], color: theme.colors.text, fontSize: 16 }}
        placeholderTextColor={theme.colors.textMuted}
      />

      {phase.kind === "idle" ? <AppText muted>Type an item and press search.</AppText> : null}
      {phase.kind === "loading" ? <StateView kind="loading" title="Searching" /> : null}
      {phase.kind === "error" ? <StateView kind="error" title="Search failed" body={phase.message} actionLabel="Try again" onAction={() => regionId && run(text, regionId)} /> : null}

      {phase.kind === "done" ? (
        <View style={{ gap: theme.spacing[4] }}>
          {phase.offline ? (
            <AppText variant="caption" style={{ color: theme.colors.warningText, backgroundColor: theme.colors.warningSurface, padding: theme.spacing[2], borderRadius: theme.radius.sm }}>
              You’re offline. Answers come from the rules saved for your council.
            </AppText>
          ) : null}
          <Results response={phase.response} regionId={regionId ?? ""} />
        </View>
      ) : null}
    </Screen>
  );
}

function Results({ response, regionId }: { response: SearchResponse; regionId: string }) {
  const theme = useTheme();

  if (response.status === "unknown" && response.unknown) {
    const withoutRule = response.unknown.reason === "item_known_no_rule";
    return (
      <StateView
        kind="unknown"
        title={withoutRule ? "We know this item, but not the bin yet" : "We don't know this one yet"}
        body={
          withoutRule
            ? "We don't have an approved rule for your council for this item yet. Tell us and we'll check it."
            : "Try a simpler word, or tell us what you were looking for."
        }
        actionLabel="Tell us about it"
        onAction={() =>
          router.push({ pathname: "/report", params: { regionId, query: response.query, kind: "unknown_item" } })
        }
      />
    );
  }

  const sections = response.groups.map((g) => ({ key: g.bin_category, label: g.label, bin: g.bin_category, results: g.results }));

  return (
    <View style={{ gap: theme.spacing[4] }}>
      {response.status === "candidates" ? (
        <AppText variant="title" accessibilityRole="header">
          More than one item matches. Choose the one you mean.
        </AppText>
      ) : null}
      {sections.map((s) => (
        <View key={s.key} style={{ gap: theme.spacing[2] }}>
          <BinBadge category={s.bin} label={s.label} icon={s.results[0]?.rule?.icon ?? "recycle"} />
          {s.results.map((r) => (
            <ResultRow key={r.item.id} result={r} regionId={regionId} />
          ))}
        </View>
      ))}
      {response.status === "candidates" && response.candidates.some((c) => !c.rule) ? (
        <View style={{ gap: theme.spacing[2] }}>
          <AppText variant="bodyStrong">No approved rule yet</AppText>
          {response.candidates
            .filter((c) => !c.rule)
            .map((c) => (
              <ResultRow key={c.item.id} result={c} regionId={regionId} />
            ))}
        </View>
      ) : null}
    </View>
  );
}

function ResultRow({ result, regionId }: { result: SearchResult; regionId: string }) {
  const theme = useTheme();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${result.item.name}${result.rule ? `, ${result.rule.bin_label}` : ", no rule yet"}`}
      onPress={() => router.push(`/result/${regionId}/${result.item.id}`)}
      style={{ minHeight: theme.minTouch, justifyContent: "center", padding: theme.spacing[3], borderRadius: theme.radius.md, borderWidth: 1, borderColor: theme.colors.border, gap: theme.spacing[1] }}
    >
      <AppText variant="bodyStrong">{result.item.name}</AppText>
      <AppText variant="caption" muted>
        {result.rule ? result.rule.bin_label : "No approved rule yet"}
      </AppText>
    </Pressable>
  );
}
