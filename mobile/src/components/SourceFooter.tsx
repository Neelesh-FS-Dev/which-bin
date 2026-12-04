import { Linking, Pressable, View } from "react-native";

import type { Confidence, Source } from "../api/types";
import { useTheme } from "../theme/theme";
import { AppText } from "./AppText";

const CONFIDENCE_LABEL: Record<Confidence, string> = {
  high: "High confidence: official council dataset",
  medium: "Medium confidence: council or national guidance",
  low: "Low confidence: checked by a maintainer",
};

// Every result shows where it came from and when it was checked. This is the accuracy promise, so it is never hidden.
export function SourceFooter({ source, verifiedOn, confidence }: { source: Source; verifiedOn: string; confidence: Confidence }) {
  const theme = useTheme();
  return (
    <View style={{ gap: theme.spacing[2], borderTopWidth: 1, borderColor: theme.colors.border, paddingTop: theme.spacing[3] }}>
      <AppText variant="caption" muted>
        Source:{" "}
        <AppText variant="caption" muted>
          {source.name}
        </AppText>
      </AppText>
      <AppText variant="caption" muted>
        Checked on {verifiedOn}. {CONFIDENCE_LABEL[confidence]}.
      </AppText>
      <Pressable
        accessibilityRole="link"
        accessibilityLabel={`Open source: ${source.name}`}
        onPress={() => Linking.openURL(source.url)}
        style={{ minHeight: theme.minTouch, justifyContent: "center" }}
      >
        <AppText variant="bodyStrong" style={{ color: theme.colors.primary }}>
          Open the source
        </AppText>
      </Pressable>
    </View>
  );
}
