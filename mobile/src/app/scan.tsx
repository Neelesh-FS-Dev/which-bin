import { useRef, useState } from "react";
import { Pressable, TextInput, View } from "react-native";
import { CameraView, useCameraPermissions, type BarcodeScanningResult } from "expo-camera";
import * as Haptics from "expo-haptics";
import { router } from "expo-router";

import { AppText } from "../components/AppText";
import { Screen } from "../components/Screen";
import { StateView } from "../components/StateView";
import { useTheme } from "../theme/theme";

// EAN and UPC are the retail barcodes Open Food Facts covers. Other symbologies are ignored.
const BARCODE_TYPES = ["ean13", "ean8", "upc_a", "upc_e"] as const;

export default function Scan() {
  const theme = useTheme();
  const [permission, requestPermission] = useCameraPermissions();
  const [manual, setManual] = useState("");
  const [manualError, setManualError] = useState<string | null>(null);
  const handled = useRef(false);

  function open(code: string) {
    if (handled.current) return;
    handled.current = true;
    void Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
    router.push(`/product/${code}`);
    // Allow another scan once the user comes back to this screen.
    setTimeout(() => (handled.current = false), 1500);
  }

  function onScanned(result: BarcodeScanningResult) {
    open(result.data);
  }

  function submitManual() {
    const digits = manual.replace(/\s+/g, "");
    if (!/^\d{8,14}$/.test(digits)) {
      setManualError("Enter the 8 to 14 digits under the barcode.");
      return;
    }
    setManualError(null);
    open(digits);
  }

  return (
    <Screen scrollEnabled={false}>
      {!permission ? null : !permission.granted ? (
        <StateView
          kind="empty"
          title="Camera access needed to scan"
          body="The camera only reads barcodes. Photos are not taken or stored. You can type the number instead."
          actionLabel={permission.canAskAgain ? "Allow camera" : undefined}
          onAction={requestPermission}
        />
      ) : (
        <View style={{ aspectRatio: 3 / 4, borderRadius: theme.radius.md, overflow: "hidden", backgroundColor: "#000" }}>
          <CameraView
            style={{ flex: 1 }}
            barcodeScannerSettings={{ barcodeTypes: [...BARCODE_TYPES] }}
            onBarcodeScanned={onScanned}
            accessibilityLabel="Camera. Point it at a barcode."
          />
          <View pointerEvents="none" style={{ position: "absolute", inset: "20%", borderWidth: 2, borderColor: theme.colors.onPrimary, borderRadius: theme.radius.sm }} />
        </View>
      )}
      <AppText muted>Hold the barcode inside the frame. It scans on its own.</AppText>

      <View style={{ gap: theme.spacing[2] }}>
        <AppText variant="title" accessibilityRole="header">
          Or type the barcode
        </AppText>
        <TextInput
          accessibilityLabel="Barcode number"
          keyboardType="number-pad"
          value={manual}
          onChangeText={setManual}
          onSubmitEditing={submitManual}
          returnKeyType="go"
          maxLength={20}
          style={{ minHeight: theme.minTouch, borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.sm, paddingHorizontal: theme.spacing[3], color: theme.colors.text, fontSize: 16 }}
          placeholder="For example 5000112637922"
          placeholderTextColor={theme.colors.textMuted}
        />
        {manualError ? <AppText style={{ color: theme.colors.danger }}>{manualError}</AppText> : null}
        <Pressable
          accessibilityRole="button"
          onPress={submitManual}
          style={{ minHeight: theme.minTouch, justifyContent: "center", padding: theme.spacing[3], borderRadius: theme.radius.md, backgroundColor: theme.colors.primary }}
        >
          <AppText variant="bodyStrong" style={{ color: theme.colors.onPrimary }}>
            Look up this barcode
          </AppText>
        </Pressable>
      </View>
    </Screen>
  );
}
