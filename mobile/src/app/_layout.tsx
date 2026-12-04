import "../lib/sentry";

import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";

import { useTheme } from "../theme/theme";

export default function RootLayout() {
  const theme = useTheme();
  return (
    <>
      <StatusBar style={theme.mode === "dark" ? "light" : "dark"} />
      <Stack
        screenOptions={{
          headerStyle: { backgroundColor: theme.colors.surface },
          headerTintColor: theme.colors.text,
          contentStyle: { backgroundColor: theme.colors.background },
        }}
      >
        <Stack.Screen name="index" options={{ title: "Which Bin" }} />
        <Stack.Screen name="onboarding" options={{ title: "Set up", headerBackVisible: false }} />
        <Stack.Screen name="search" options={{ title: "Search" }} />
        <Stack.Screen name="scan" options={{ title: "Scan a barcode" }} />
        <Stack.Screen name="product/[barcode]" options={{ title: "Product" }} />
        <Stack.Screen name="result/[regionId]/[itemId]" options={{ title: "Bin" }} />
        <Stack.Screen name="unknown" options={{ title: "Not in our rules yet" }} />
        <Stack.Screen name="report" options={{ title: "Report a problem" }} />
        <Stack.Screen name="area" options={{ title: "Your area" }} />
        <Stack.Screen name="settings" options={{ title: "Settings" }} />
      </Stack>
    </>
  );
}
