import React from "react";
import { AbsoluteFill, Easing, Img, Sequence, interpolate, staticFile, useCurrentFrame } from "remotion";
import { C, FONT, STAGE } from "./tokens";
import { LiveBeat } from "./live";
import { FPS, LINKS, beat, captionAt, type BeatId } from "./timing";

export type Format = "vertical" | "landscape";
export type PromoProps = { reducedMotion: boolean; format: Format };

const WHIP_FRAMES = 11; // 0.37 s, inside the 0.3 to 0.4 s brief
const easeOut = Easing.bezier(0.16, 1, 0.3, 1);

// Entry transitions. The brief allows at most four styles. This file uses two: a whip-pan slide and a fade.
// Under reduced motion the whip-pan becomes a fade.
function entry(f: number, kind: "whip" | "fade" | "none", reduced: boolean): React.CSSProperties {
  if (kind === "none" || f >= WHIP_FRAMES) return {};
  const p = interpolate(f, [0, WHIP_FRAMES], [0, 1], { extrapolateRight: "clamp" });
  if (kind === "whip" && !reduced) {
    return { transform: `translateX(${(1 - easeOut(p)) * STAGE}px)` };
  }
  return { opacity: p };
}

// Exit: the beat's own length is `holdFrames`. For the transition frames after that, the beat leaves the way the next one enters.
function exitStyle(f: number, holdFrames: number, kind: "whip" | "fade" | "none", reduced: boolean): React.CSSProperties {
  if (f < holdFrames) return {};
  const p = interpolate(f - holdFrames, [0, WHIP_FRAMES], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  if (kind === "whip" && !reduced) {
    return { transform: `translateX(${-easeOut(p) * STAGE}px)` };
  }
  return { opacity: 1 - p };
}

const Entry: React.FC<{ kind: "whip" | "fade" | "none"; reduced: boolean; holdFrames: number; exitKind: "whip" | "fade" | "none" | null; children: React.ReactNode }> = ({ kind, reduced, holdFrames, exitKind, children }) => {
  const f = useCurrentFrame();
  const style = { ...entry(f, kind, reduced), ...(exitKind ? exitStyle(f, holdFrames, exitKind, reduced) : {}) };
  return <AbsoluteFill style={style}>{children}</AbsoluteFill>;
};

// Logo reveal: bloom and scale, timed to the rising tone (rise.wav, 1.2 s).
const LogoBeat: React.FC = () => {
  const f = useCurrentFrame();
  const bloomOpacity = interpolate(f, [0, 18, 36, 70], [0.3, 0.9, 1, 0.8], { extrapolateRight: "clamp" });
  const bloomScale = interpolate(f, [0, 36], [0.7, 1], { extrapolateRight: "clamp", easing: easeOut });
  const iconScale = interpolate(f, [0, 36], [0.62, 1], { extrapolateRight: "clamp", easing: easeOut });
  const iconOpacity = interpolate(f, [0, 12], [0.35, 1], { extrapolateRight: "clamp" });
  const flash = Math.max(0, 0.22 - Math.abs(f - 36) * 0.03);
  const wordOpacity = interpolate(f, [30, 48], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const wordY = interpolate(f, [30, 48], [22, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: easeOut });
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div
        style={{
          position: "absolute",
          width: 820,
          height: 820,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${C.accentTint} 0%, rgba(29,78,216,0) 68%)`,
          opacity: bloomOpacity,
          transform: `scale(${bloomScale})`,
        }}
      />
      <Img
        src={staticFile("brand/icon.png")}
        style={{ width: 300, height: 300, borderRadius: 66, transform: `scale(${iconScale})`, opacity: iconOpacity, boxShadow: "0 30px 60px rgba(20,32,27,0.22)" }}
      />
      <div
        style={{
          position: "absolute",
          top: 700,
          fontFamily: FONT,
          fontWeight: 800,
          fontSize: 118,
          letterSpacing: "-0.02em",
          color: C.text,
          opacity: wordOpacity,
          transform: `translateY(${wordY}px)`,
        }}
      >
        Which Bin
      </div>
      <AbsoluteFill style={{ background: "#FFFFFF", opacity: flash, pointerEvents: "none" }} />
    </AbsoluteFill>
  );
};

// Hook: the problem in one short line, large type.
const HookBeat: React.FC = () => {
  const f = useCurrentFrame();
  const words = ["Which", "bin", "does", "it", "go", "in?"];
  const bar = interpolate(f, [40, 62], [0, 260], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: easeOut });
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ fontFamily: FONT, fontWeight: 800, fontSize: 132, lineHeight: 1.08, letterSpacing: "-0.03em", color: C.text, textAlign: "center", maxWidth: 900 }}>
        {words.map((w, i) => {
          const start = 4 + i * 6;
          const o = interpolate(f, [start, start + 10], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          const y = interpolate(f, [start, start + 10], [30, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: easeOut });
          return (
            <span key={w} style={{ display: "inline-block", opacity: o, transform: `translateY(${y}px)`, marginRight: 26 }}>
              {w}
            </span>
          );
        })}
        <div style={{ height: 12, width: bar, margin: "36px auto 0", borderRadius: 6, background: C.accent }} />
      </div>
    </AbsoluteFill>
  );
};

// Features: three cards, staggered 0.1 s (3 frames) apart.
const Icon: React.FC<{ kind: "approved" | "offline" | "source" }> = ({ kind }) => {
  const common = { width: 52, height: 52, viewBox: "0 0 48 48", fill: "none", stroke: C.accent, strokeWidth: 3.2, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  if (kind === "approved") {
    return (
      <svg {...common}>
        <circle cx="24" cy="24" r="19" />
        <path d="M15 24.5 L21.5 31 L33.5 17.5" />
      </svg>
    );
  }
  if (kind === "offline") {
    return (
      <svg {...common}>
        <rect x="15" y="6" width="18" height="36" rx="4" />
        <path d="M21 36 H27" />
        <path d="M6 6 L42 42" />
      </svg>
    );
  }
  return (
    <svg {...common}>
      <path d="M13 6 H28 L36 14 V42 H13 Z" />
      <path d="M28 6 V14 H36" />
      <path d="M19 24 H30" />
      <path d="M19 31 H30" />
    </svg>
  );
};

const FEATURES: { icon: "approved" | "offline" | "source"; title: string; line: string }[] = [
  { icon: "approved", title: "Approved rules", line: "Only answers a reviewer has approved." },
  { icon: "offline", title: "Works offline", line: "Your council's rules are saved on the phone." },
  { icon: "source", title: "Shows its source", line: "Each answer shows its source and check date." },
];

const FeaturesBeat: React.FC<{ reduced: boolean }> = ({ reduced }) => {
  const f = useCurrentFrame();
  const headOpacity = interpolate(f, [0, 12], [0, 1], { extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ alignItems: "center" }}>
      <div style={{ position: "absolute", top: 170, fontFamily: FONT, fontWeight: 800, fontSize: 96, color: C.text, opacity: headOpacity, letterSpacing: "-0.02em" }}>
        Three things
      </div>
      <div style={{ position: "absolute", top: 360, left: 60, width: 960, display: "flex", gap: 30 }}>
        {FEATURES.map((card, i) => {
          const start = i * 3; // 0.1 s apart
          const o = interpolate(f, [start, start + 12], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          const y = reduced ? 0 : interpolate(f, [start, start + 12], [40, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: easeOut });
          return (
            <div
              key={card.title}
              style={{
                flex: 1,
                height: 420,
                background: C.card,
                border: "1.5px solid #DCE3DF",
                borderRadius: 24,
                padding: 30,
                boxSizing: "border-box",
                display: "flex",
                flexDirection: "column",
                gap: 22,
                opacity: o,
                transform: `translateY(${y}px)`,
                boxShadow: "0 12px 30px rgba(20,32,27,0.08)",
              }}
            >
              <div style={{ width: 92, height: 92, borderRadius: "50%", background: C.accentTint, display: "flex", alignItems: "center", justifyContent: "center" }}>
                <Icon kind={card.icon} />
              </div>
              <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: 40, lineHeight: 1.1, color: C.text }}>{card.title}</div>
              <div style={{ fontFamily: FONT, fontWeight: 400, fontSize: 27, lineHeight: 1.35, color: C.muted }}>{card.line}</div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

// Built with: stack names from facts.json, each chip staggered 0.1 s apart.
const STACK = ["Expo SDK 58", "React Native 0.88", "FastAPI", "PostgreSQL 16", "Redis 7"];
const BuiltBeat: React.FC = () => {
  const f = useCurrentFrame();
  const headOpacity = interpolate(f, [0, 12], [0, 1], { extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ position: "absolute", top: 220, fontFamily: FONT, fontWeight: 800, fontSize: 96, color: C.text, opacity: headOpacity, letterSpacing: "-0.02em" }}>
        Built with
      </div>
      <div style={{ position: "absolute", top: 430, left: 70, width: 940, display: "flex", flexWrap: "wrap", justifyContent: "center", gap: 26 }}>
        {STACK.map((name, i) => {
          const start = 4 + i * 3;
          const o = interpolate(f, [start, start + 10], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          const y = interpolate(f, [start, start + 10], [24, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: easeOut });
          return (
            <div
              key={name}
              style={{
                fontFamily: FONT,
                fontWeight: 700,
                fontSize: 42,
                color: C.primary,
                background: C.card,
                border: `3px solid ${C.primary}`,
                borderRadius: 999,
                padding: "18px 34px",
                opacity: o,
                transform: `translateY(${y}px)`,
              }}
            >
              {name}
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

// End card: app link, repo link, logo. Fades in (the one fade in the piece).
const CtaBeat: React.FC = () => {
  const f = useCurrentFrame();
  const appLabel = LINKS.appUrl ?? "[app link to be added]";
  const o = interpolate(f, [0, 16], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", opacity: o }}>
      <Img src={staticFile("brand/icon.png")} style={{ position: "absolute", top: 210, width: 170, height: 170, borderRadius: 38, boxShadow: "0 20px 40px rgba(20,32,27,0.18)" }} />
      <div style={{ position: "absolute", top: 420, fontFamily: FONT, fontWeight: 800, fontSize: 92, color: C.text, letterSpacing: "-0.02em" }}>Which Bin</div>
      <div style={{ position: "absolute", top: 580, width: 940, textAlign: "center", fontFamily: FONT }}>
        <div style={{ fontSize: 30, color: C.muted, fontWeight: 600 }}>Live app</div>
        <div style={{ fontSize: 42, color: C.accent, fontWeight: 700, marginTop: 6, wordBreak: "break-all" }}>{appLabel}</div>
        <div style={{ fontSize: 30, color: C.muted, fontWeight: 600, marginTop: 40 }}>Code</div>
        <div style={{ fontSize: 42, color: C.primary, fontWeight: 700, marginTop: 6 }}>{LINKS.repoLabel}</div>
      </div>
    </AbsoluteFill>
  );
};

// Brand mark and caption. Both stay inside the 1080 x 1080 stage.
const BrandMark: React.FC = () => {
  const f = useCurrentFrame();
  const o = interpolate(f, [0, 12], [0, 1], { extrapolateRight: "clamp" });
  return (
    <div style={{ position: "absolute", top: 46, left: 60, display: "flex", alignItems: "center", gap: 16, opacity: o, fontFamily: FONT, fontWeight: 700, fontSize: 30, color: C.text }}>
      <Img src={staticFile("brand/icon.png")} style={{ width: 52, height: 52, borderRadius: 13 }} />
      Which Bin
    </div>
  );
};

const CaptionLayer: React.FC = () => {
  const f = useCurrentFrame();
  const cap = captionAt(f / FPS);
  if (!cap) return null;
  return (
    <div
      style={{
        position: "absolute",
        left: 60,
        right: 60,
        bottom: 56,
        display: "flex",
        justifyContent: "center",
      }}
    >
      <div
        style={{
          fontFamily: FONT,
          fontWeight: 600,
          fontSize: 38,
          lineHeight: 1.25,
          color: C.text,
          background: "rgba(255,255,255,0.94)",
          borderRadius: 18,
          padding: "16px 28px",
          textAlign: "center",
          boxShadow: "0 6px 18px rgba(20,32,27,0.12)",
        }}
      >
        {cap.lines.map((l) => (
          <div key={l}>{l}</div>
        ))}
      </div>
    </div>
  );
};

// Beat layout. Each beat's start and length come from the timeline (timing.ts).
const BEATS: { id: BeatId; kind: "whip" | "fade" | "none"; render: (reduced: boolean) => React.ReactNode }[] = [
  { id: "b1_logo", kind: "none", render: () => <LogoBeat /> }, // the logo is visible from frame 0
  { id: "b2_hook", kind: "whip", render: () => <HookBeat /> },
  { id: "b3_live", kind: "whip", render: (r) => <LiveBeat reducedMotion={r} /> },
  { id: "b4_features", kind: "whip", render: (r) => <FeaturesBeat reduced={r} /> },
  { id: "b5_built", kind: "whip", render: () => <BuiltBeat /> },
  { id: "b6_cta", kind: "fade", render: () => <CtaBeat /> },
];

// The 1080 x 1080 stage. Everything visible sits inside it, so both formats show the same content.
const Stage: React.FC<{ format: Format; children: React.ReactNode }> = ({ format, children }) => {
  const left = format === "landscape" ? (1920 - STAGE) / 2 : 0;
  const top = format === "vertical" ? (1350 - STAGE) / 2 : 0;
  return (
    <AbsoluteFill style={{ background: C.bg, fontFamily: FONT }}>
      <div style={{ position: "absolute", left, top, width: STAGE, height: STAGE, overflow: "hidden" }}>{children}</div>
    </AbsoluteFill>
  );
};

export const Promo: React.FC<PromoProps> = ({ reducedMotion, format }) => {
  const showBrandFrom = beat("b2_hook").startFrame;
  const frame = useCurrentFrame();
  return (
    <Stage format={format}>
      {BEATS.map((b, i) => {
        const bt = beat(b.id);
        const next = BEATS[i + 1];
        const exitKind = next ? next.kind : null;
        const extra = next ? WHIP_FRAMES : 0; // the outgoing beat stays on screen while the next one transitions in
        return (
          <Sequence key={b.id} from={bt.startFrame} durationInFrames={bt.frames + extra} layout="none">
            <Entry kind={b.kind} reduced={reducedMotion} holdFrames={bt.frames} exitKind={exitKind}>
              {b.render(reducedMotion)}
            </Entry>
          </Sequence>
        );
      })}
      {frame >= showBrandFrom ? <BrandMark /> : null}
      <CaptionLayer />
    </Stage>
  );
};
