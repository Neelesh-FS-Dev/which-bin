import { useState } from "react";
import { Pressable, TextInput, View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";

import { ApiError, NetworkError, createChallenge, submitReport, type ReportBody } from "../api/client";
import { AppText } from "../components/AppText";
import { Screen } from "../components/Screen";
import { StateView } from "../components/StateView";
import { solveChallenge } from "../api/pow";
import { deviceId } from "../lib/session";
import { useTheme } from "../theme/theme";

type Kind = ReportBody["kind"];

const OPTIONS: { kind: Kind; label: string }[] = [
  { kind: "incorrect_result", label: "The bin is wrong" },
  { kind: "unknown_item", label: "The item isn't listed" },
  { kind: "other", label: "Something else" },
];

// Reports never change a rule. A reviewer reads them, and any fix is a new reviewed version.
export default function Report() {
  const theme = useTheme();
  const params = useLocalSearchParams<{ regionId: string; itemId?: string; ruleId?: string; version?: string; query?: string; kind?: Kind }>();
  const [kind, setKind] = useState<Kind>(params.kind ?? "other");
  const [note, setNote] = useState("");
  const [status, setStatus] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [message, setMessage] = useState<string | null>(null);

  async function send() {
    setStatus("sending");
    setMessage(null);
    try {
      const device = await deviceId();
      const challenge = await createChallenge(device);
      const solution = await solveChallenge(challenge.nonce, challenge.difficulty_bits);
      const body: ReportBody = {
        kind,
        region_id: params.regionId,
        query: params.query || undefined,
        item_id: params.itemId || undefined,
        rule_version_id: params.ruleId && params.version ? `${params.ruleId}:${params.version}` : undefined,
        note: note.trim() || undefined,
        challenge_id: challenge.challenge_id,
        solution,
      };
      await submitReport(body, device);
      setStatus("sent");
    } catch (err) {
      setStatus("error");
      if (err instanceof NetworkError) setMessage("You're offline. Send it again when you're connected.");
      else if (err instanceof ApiError && err.status === 429) setMessage("You've sent a few reports already. Try again later.");
      else setMessage("We couldn't send this just now. Try again in a moment.");
    }
  }

  if (status === "sent") {
    return (
      <StateView
        kind="empty"
        title="Thanks, we've got it"
        body="We review reports regularly, but we can't promise a specific response time."
        actionLabel="Back to home"
        onAction={() => router.replace("/")}
      />
    );
  }

  return (
    <Screen>
      <AppText variant="title" accessibilityRole="header">
        What’s wrong?
      </AppText>
      {OPTIONS.map((o) => {
        const selected = kind === o.kind;
        return (
          <Pressable
            key={o.kind}
            accessibilityRole="radio"
            accessibilityState={{ checked: selected }}
            accessibilityLabel={o.label}
            onPress={() => setKind(o.kind)}
            style={{ minHeight: theme.minTouch, flexDirection: "row", alignItems: "center", gap: theme.spacing[3], padding: theme.spacing[3], borderRadius: theme.radius.md, borderWidth: 2, borderColor: selected ? theme.colors.primary : theme.colors.border }}
          >
            <View style={{ width: 20, height: 20, borderRadius: 10, borderWidth: 2, borderColor: theme.colors.primary, backgroundColor: selected ? theme.colors.primary : "transparent" }} />
            <AppText>{o.label}</AppText>
          </Pressable>
        );
      })}

      <TextInput
        accessibilityLabel="Optional note, up to 500 characters"
        placeholder="Optional: what should it be?"
        multiline
        maxLength={500}
        value={note}
        onChangeText={setNote}
        textAlignVertical="top"
        style={{ minHeight: 120, borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.sm, padding: theme.spacing[3], color: theme.colors.text, fontSize: 16 }}
        placeholderTextColor={theme.colors.textMuted}
      />
      <AppText variant="caption" muted>
        We keep your note and the rule you saw. We don’t keep your name or location. Your device gets a random ID for limits.
      </AppText>

      {message ? <AppText style={{ color: theme.colors.danger }}>{message}</AppText> : null}

      <Pressable
        accessibilityRole="button"
        disabled={status === "sending"}
        onPress={send}
        style={{ minHeight: theme.minTouch, justifyContent: "center", padding: theme.spacing[4], borderRadius: theme.radius.md, backgroundColor: theme.colors.primary, opacity: status === "sending" ? 0.6 : 1 }}
      >
        <AppText variant="bodyStrong" style={{ color: theme.colors.onPrimary }}>
          {status === "sending" ? "Sending…" : "Send report"}
        </AppText>
      </Pressable>
    </Screen>
  );
}
