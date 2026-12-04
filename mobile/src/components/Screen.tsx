import { ScrollView, type ScrollViewProps } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useTheme } from "../theme/theme";

// Standard screen body: theme background, consistent padding, and bottom inset so content clears the home indicator.
export function Screen({ children, ...rest }: ScrollViewProps) {
  const theme = useTheme();
  const insets = useSafeAreaInsets();
  return (
    <ScrollView
      keyboardShouldPersistTaps="handled"
      contentInsetAdjustmentBehavior="automatic"
      contentContainerStyle={{
        padding: theme.spacing[4],
        paddingBottom: insets.bottom + theme.spacing[8],
        gap: theme.spacing[4],
      }}
      style={{ flex: 1, backgroundColor: theme.colors.background }}
      {...rest}
    >
      {children}
    </ScrollView>
  );
}
