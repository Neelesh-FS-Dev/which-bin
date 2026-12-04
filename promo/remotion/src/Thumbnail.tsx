import React from "react";
import { AbsoluteFill, Img, staticFile } from "remotion";
import { C, FONT } from "./tokens";

// Thumbnail: the logo and the project name on the brand primary colour (design/tokens.json color.light.primary).
export const Thumbnail: React.FC = () => (
  <AbsoluteFill style={{ background: C.primary, alignItems: "center", justifyContent: "center", fontFamily: FONT }}>
    <div style={{ display: "flex", alignItems: "center", gap: 56 }}>
      <Img src={staticFile("brand/icon.png")} style={{ width: 230, height: 230, borderRadius: 52, boxShadow: "0 24px 50px rgba(0,0,0,0.25)" }} />
      <div style={{ color: C.onPrimary, fontWeight: 800, fontSize: 130, letterSpacing: "-0.03em", lineHeight: 1 }}>Which Bin</div>
    </div>
  </AbsoluteFill>
);
