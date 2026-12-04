// Timing is read from data files that promo/build/sync_remotion.py writes from the measured timeline.
// Nothing here is hand-typed timing: change script.json, then re-run the build, not this file.
import timelineJson from "./data/timeline.json";
import captionsJson from "./data/captions.json";
import linksJson from "./data/links.json";
import liveMetaJson from "./data/live-meta.json";
import cursorJson from "./data/cursor-path.json";

export const FPS = 30;

export type BeatId = "b1_logo" | "b2_hook" | "b3_live" | "b4_features" | "b5_built" | "b6_cta";

type TimelineBeat = { id: BeatId; start: number; end: number; duration_s: number };
type Timeline = {
  total_s: number;
  target_s: number;
  fps: number;
  voice_mode: string;
  live_beat_source: string;
  flow_starts_s: number[]; // seconds from the live beat's start: flows A, B, C (planned, or measured after a recording)
  flow_starts_source: string;
  beats: TimelineBeat[];
};

export const TIMELINE = timelineJson as unknown as Timeline;

export const beat = (id: BeatId) => {
  const b = TIMELINE.beats.find((x) => x.id === id);
  if (!b) throw new Error(`timeline has no beat ${id}`);
  const startFrame = Math.round(b.start * FPS);
  const endFrame = Math.round(b.end * FPS);
  return { ...b, startFrame, frames: endFrame - startFrame };
};

export const TOTAL_FRAMES = Math.round(TIMELINE.total_s * FPS);

// Captions from the measured voiceover (captions.py output).
export type Caption = { id: string; start: number; end: number; lines: string[] };
export const CAPTIONS = (captionsJson as { cues: Caption[] }).cues;
export const captionAt = (t: number): Caption | undefined => CAPTIONS.find((c) => t >= c.start && t < c.end);

// Links. appUrl is null until the live web URL is given. A final render refuses to run with null.
export const LINKS = linksJson as { appUrl: string | null; repoUrl: string; repoLabel: string };

// Live recording metadata. present=false means no clip yet (draft frames only).
export const LIVE = liveMetaJson as { present: boolean; file?: string; duration_s?: number; width?: number; height?: number };

// Cursor path recorded by the Playwright capture (promo/cursor-path.json). events are in seconds from the clip start.
export type CursorEvent =
  | { t: number; type: "move"; x: number; y: number }
  | { t: number; type: "click"; x: number; y: number; rect?: { x: number; y: number; w: number; h: number } };
// viewport uses width/height, the same keys recorder/record.mjs writes.
export const CURSOR = cursorJson as { viewport?: { width: number; height: number }; events: CursorEvent[] };
