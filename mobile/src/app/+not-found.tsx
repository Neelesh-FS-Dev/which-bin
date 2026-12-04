import { Link, Stack } from "expo-router";

import { AppText } from "../components/AppText";
import { Screen } from "../components/Screen";

export default function NotFound() {
  return (
    <>
      <Stack.Screen options={{ title: "Not found" }} />
      <Screen>
        <AppText variant="title">This page doesn’t exist.</AppText>
        <Link href="/" accessibilityRole="link">
          <AppText variant="bodyStrong">Go to home</AppText>
        </Link>
      </Screen>
    </>
  );
}
