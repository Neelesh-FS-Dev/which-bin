import { useEffect, useState } from "react";
import { Alert, Pressable, TextInput } from "react-native";
import * as Location from "expo-location";
import { router } from "expo-router";

import { AppText } from "../components/AppText";
import { Screen } from "../components/Screen";
import { StateView } from "../components/StateView";
import type { Region } from "../api/types";
import { chooseRegion, regionsCached, syncCatalogue } from "../lib/session";
import { useTheme } from "../theme/theme";

// Location is used once, on the phone, to pick a council. Coordinates are not stored or sent to us.
// The phone's map service turns them into a postcode, and only the outward code (for example GU1) is matched locally.
export default function Onboarding() {
  const theme = useTheme();
  const [regions, setRegions] = useState<Region[] | null>(null);
  const [district, setDistrict] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void regionsCached().then(setRegions);
  }, []);

  async function pick(region: Region) {
    setBusy(true);
    await chooseRegion(region.id);
    await syncCatalogue(region.id);
    router.replace("/");
  }

  async function useLocation() {
    setMessage(null);
    const perm = await Location.requestForegroundPermissionsAsync();
    if (!perm.granted) {
      setMessage("No problem. Choose your council below.");
      return;
    }
    setBusy(true);
    try {
      const pos = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Low });
      const [place] = await Location.reverseGeocodeAsync({
        latitude: pos.coords.latitude,
        longitude: pos.coords.longitude,
      });
      const outward = place?.postalCode?.split(" ")[0]?.toUpperCase();
      const match = regions?.find((r) => outward && r.postcode_districts.includes(outward));
      if (match) {
        await pick(match);
        return;
      }
      setMessage("We don't cover your area yet. Choose a nearby council below, or tell us you need coverage.");
    } catch {
      Alert.alert("Couldn't find your location", "Choose your council below instead.");
    } finally {
      setBusy(false);
    }
  }

  function matchDistrict() {
    const d = district.trim().toUpperCase().replace(/\s+/g, "");
    const match = regions?.find((r) => r.postcode_districts.includes(d));
    if (match) void pick(match);
    else setMessage(`We don't have rules for ${d || "that code"} yet.`);
  }

  return (
    <Screen>
      <AppText variant="headline" accessibilityRole="header">
        Find out which bin
      </AppText>
      <AppText muted>
        Choose your council once. Rules for it are saved to your phone, so the answers still work offline.
      </AppText>

      <Pressable
        accessibilityRole="button"
        accessibilityLabel="Use my location to choose my council"
        disabled={busy}
        onPress={useLocation}
        style={{ minHeight: theme.minTouch, justifyContent: "center", padding: theme.spacing[4], borderRadius: theme.radius.md, backgroundColor: theme.colors.primary }}
      >
        <AppText variant="bodyStrong" style={{ color: theme.colors.onPrimary }}>
          Use my location
        </AppText>
      </Pressable>
      <AppText variant="caption" muted>
        Used once to find your council. Not stored, not sent to us.
      </AppText>

      {message ? <AppText>{message}</AppText> : null}

      <AppText variant="title" accessibilityRole="header">
        Or choose a council
      </AppText>
      <TextInput
        accessibilityLabel="Postcode district, for example GU1"
        placeholder="Postcode district, e.g. GU1"
        autoCapitalize="characters"
        autoCorrect={false}
        maxLength={8}
        value={district}
        onChangeText={setDistrict}
        onSubmitEditing={matchDistrict}
        returnKeyType="go"
        style={{ minHeight: theme.minTouch, borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.sm, paddingHorizontal: theme.spacing[3], color: theme.colors.text, fontSize: 16 }}
        placeholderTextColor={theme.colors.textMuted}
      />

      {regions === null ? (
        <StateView kind="loading" title="Loading councils" />
      ) : regions.length === 0 ? (
        <StateView kind="offline" title="No councils saved yet" body="Connect to the internet once to download the list." />
      ) : (
        regions.map((r) => (
          <Pressable
            key={r.id}
            accessibilityRole="button"
            accessibilityLabel={`Choose ${r.name}`}
            disabled={busy}
            onPress={() => pick(r)}
            style={{ minHeight: theme.minTouch, justifyContent: "center", padding: theme.spacing[3], borderRadius: theme.radius.md, borderWidth: 1, borderColor: theme.colors.border }}
          >
            <AppText variant="bodyStrong">{r.name}</AppText>
            <AppText variant="caption" muted>
              {r.postcode_districts.join(", ")}
            </AppText>
          </Pressable>
        ))
      )}
    </Screen>
  );
}
