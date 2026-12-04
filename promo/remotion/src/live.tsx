import React from "react";
import { AbsoluteFill, interpolate, OffthreadVideo, staticFile, useCurrentFrame } from "remotion";
import { C, FONT, PHONE } from "./tokens";
import { CURSOR, FPS, LIVE, TIMELINE, beat, type CursorEvent } from "./timing";

// The live beat plays the Playwright recording of the web app at 390 x 844.
// The cursor, ripple and press are drawn from promo/cursor-path.json, so they match the recorded clicks.
// Layout numbers are in 1080 x 1080 stage pixels.
const PHONE_OUTER_W = 300;
const PHONE_BEZEL = 8;
const SCREEN_W = PHONE_OUTER_W - PHONE_BEZEL * 2;
const SCREEN_H = Math.round((SCREEN_W * PHONE.h) / PHONE.w);
const PHONE_OUTER_H = SCREEN_H + PHONE_BEZEL * 2;
const PHONE_TOP = 262;
const PHONE_LEFT = (1080 - PHONE_OUTER_W) / 2;

const easeInOut = (p: number) => (p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2);
const easeOut = (p: number) => 1 - Math.pow(1 - p, 3);

// Which flow is on screen. The starts come from the timeline: planned until the recording exists, measured after it.
const flowStarts = TIMELINE.flow_starts_s;

const FLOW_TITLES = ["Search: tin", "Offline: same answer", "Unknown item: no guess"];

export const LiveBeat: React.FC<{ reducedMotion: boolean }> = ({ reducedMotion }) => {
  const frame = useCurrentFrame();
  const t = frame / FPS;
  const sx = SCREEN_W / (CURSOR.viewport?.width ?? PHONE.w);
  const sy = SCREEN_H / (CURSOR.viewport?.height ?? PHONE.h);
  // beat() is used only so a missing beat fails at render time, not silently.
  beat("b3_live");

  // Headline follows the flow on screen.
  const flowIndex = flowStarts.reduce((acc, s, i) => (t >= s ? i : acc), 0);
  const headlineOpacity = interpolate(t, [0, 0.3], [0, 1], { extrapolateRight: "clamp" });

  const clicks = CURSOR.events.filter((e): e is Extract<CursorEvent, { type: "click" }> => e.type === "click");

  return (
    <AbsoluteFill>
      <div
        style={{
          position: "absolute",
          top: 124,
          left: 80,
          right: 80,
          textAlign: "center",
          opacity: headlineOpacity,
          fontFamily: FONT,
          fontWeight: 700,
          fontSize: 70,
          lineHeight: 1.05,
          color: C.text,
          letterSpacing: "-0.01em",
        }}
      >
        {FLOW_TITLES[flowIndex]}
      </div>

      <div
        style={{
          position: "absolute",
          left: PHONE_LEFT,
          top: PHONE_TOP,
          width: PHONE_OUTER_W,
          height: PHONE_OUTER_H,
          borderRadius: 46,
          background: C.text,
          padding: PHONE_BEZEL,
          boxSizing: "border-box",
          boxShadow: "0 24px 60px rgba(20, 32, 27, 0.25)",
        }}
      >
        <div style={{ position: "relative", width: SCREEN_W, height: SCREEN_H, borderRadius: 38, overflow: "hidden", background: C.card }}>
          {LIVE.present && LIVE.file ? (
            <OffthreadVideo src={staticFile(`raw/${LIVE.file}`)} muted style={{ width: "100%", height: "100%", objectFit: "cover" }} />
          ) : (
            <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", textAlign: "center", fontFamily: FONT, color: C.muted, fontSize: 22, padding: 24, boxSizing: "border-box" }}>
              <span>LIVE CLIP PENDING (draft only)</span>
            </div>
          )}

          {/* Press: the tapped element shrinks slightly for 180 ms. Skipped under reduced motion. */}
          {!reducedMotion && LIVE.present && LIVE.file
            ? clicks.map((c, i) => {
                if (!c.rect) return null;
                const start = c.t;
                if (t < start || t >= start + 0.18) return null;
                const p = (t - start) / 0.18;
                const s = 1 - 0.04 * Math.sin(Math.PI * p);
                const rx = c.rect.x * sx;
                const ry = c.rect.y * sy;
                const rw = c.rect.w * sx;
                const rh = c.rect.h * sy;
                return (
                  <div key={`press-${i}`} style={{ position: "absolute", left: rx, top: ry, width: rw, height: rh, overflow: "hidden" }}>
                    <div style={{ position: "absolute", left: -rx, top: -ry, width: SCREEN_W, height: SCREEN_H, transform: `scale(${s})`, transformOrigin: `${rx + rw / 2}px ${ry + rh / 2}px` }}>
                      <OffthreadVideo src={staticFile(`raw/${LIVE.file}`)} muted style={{ width: "100%", height: "100%", objectFit: "cover" }} />
                    </div>
                  </div>
                );
              })
            : null}

          {/* Ripple on each click. Under reduced motion it fades without growing. */}
          {clicks.map((c, i) => {
            const p = (t - c.t) / 0.45;
            if (p < 0 || p > 1) return null;
            const r = reducedMotion ? 26 : 6 + 40 * easeOut(p);
            return (
              <div
                key={`ripple-${i}`}
                style={{
                  position: "absolute",
                  left: c.x * sx - r,
                  top: c.y * sy - r,
                  width: r * 2,
                  height: r * 2,
                  borderRadius: "50%",
                  border: `3px solid ${C.accent}`,
                  background: C.accentTint,
                  opacity: 0.7 * (1 - p),
                  boxSizing: "border-box",
                }}
              />
            );
          })}


        </div>
      </div>
    </AbsoluteFill>
  );
};
