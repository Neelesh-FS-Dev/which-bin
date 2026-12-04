import * as Sentry from "@sentry/react-native";

// Crash reporting only, and only when a DSN is configured. No PII, no performance traces.
const dsn = process.env.EXPO_PUBLIC_SENTRY_DSN;
Sentry.init({
  dsn,
  enabled: Boolean(dsn),
  sendDefaultPii: false,
  tracesSampleRate: 0,
});
