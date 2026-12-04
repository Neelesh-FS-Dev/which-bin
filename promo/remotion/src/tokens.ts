// Brand values copied from design/tokens.json (light theme). One primary, one accent, neutral backgrounds.
// design/tokens.json color.light: primary #0B5D3B, focusRing #1D4ED8, background #FFFFFF, surface #F3F6F4, text #14201B, textMuted #4A5A53.
export const C = {
  bg: "#F3F6F4",        // surface (neutral background)
  card: "#FFFFFF",      // background (cards sit on this)
  text: "#14201B",      // text
  muted: "#4A5A53",     // textMuted
  primary: "#0B5D3B",   // primary (the one primary colour)
  onPrimary: "#FFFFFF", // onPrimary
  accent: "#1D4ED8",    // focusRing (the one accent; also the blue of the app icon)
  accentTint: "rgba(29, 78, 216, 0.16)",
  border: "#6B7C73",    // border
};

export const FONT = "Inter, system-ui, -apple-system, Helvetica, Arial, sans-serif";

// The live app is 390 x 844 CSS px (the recording viewport).
export const PHONE = { w: 390, h: 844 };

// The key content must stay inside this square (the 1080 x 1080 centre of a 4:5 or 16:9 frame).
export const STAGE = 1080;
