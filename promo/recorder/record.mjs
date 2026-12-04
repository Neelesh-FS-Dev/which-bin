#!/usr/bin/env node
// Capture the live-app beat with Playwright (Chromium), 390 x 844 at deviceScaleFactor 2, video on.
//
// Needs LIVE_WEB_URL. Without it the script stops and says so. No default URL is used.
// Output (promo/raw/ and promo/cursor-path.json by default):
//   raw/live.webm          the trimmed clip, starting at flow A
//   raw/live-meta.json     duration, size, and the clip time at which each flow starts
//   cursor-path.json       every pointer move and click, in seconds from the same clip start
//
// Optional env: OUT_DIR, CURSOR_OUT (used by tests to keep output out of promo/raw).
import { chromium } from "playwright";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createCursor, OVERLAY_INIT } from "./cursor.mjs";
import { runFlows } from "./flows.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const LIVE_WEB_URL = process.env.LIVE_WEB_URL;
if (!LIVE_WEB_URL) {
  console.error("STOP: LIVE_WEB_URL is not set. The live app URL is needed before the screen recording can run. No URL was guessed.");
  process.exit(2);
}
const OUT = process.env.OUT_DIR ?? path.resolve(here, "../raw");
const CURSOR_OUT = process.env.CURSOR_OUT ?? path.resolve(here, "../cursor-path.json");
const TARGET_S = 19.0; // the live beat's length in the brief (7 to 26 s)
const VIEW = { width: 390, height: 844 };
// Playwright records video at CSS-pixel size. A larger size pads the page into the corner of the frame
// (tested: 780 x 1688 left grey space around a 390 x 844 page), so the video is recorded at the viewport size.
// deviceScaleFactor 2 still applies to the page; it does not raise the video's resolution.
const RAW_W = VIEW.width;
const RAW_H = VIEW.height;

fs.mkdirSync(OUT, { recursive: true });
const tmpVideoDir = path.join(OUT, "_capture");
fs.rmSync(tmpVideoDir, { recursive: true, force: true });

let t0 = Date.now();
const clock = () => (Date.now() - t0) / 1000;

const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({
  viewport: VIEW,
  deviceScaleFactor: 2,
  isMobile: true,
  colorScheme: "light",
  reducedMotion: "no-preference",
  recordVideo: { dir: tmpVideoDir, size: { width: RAW_W, height: RAW_H } },
});
const page = await context.newPage();
// The clock starts when the page is created, because the video starts then. Starting it before the browser
// launch put the clip about 1.2 s out of step with the cursor path.
t0 = Date.now();
await page.addInitScript(OVERLAY_INIT);
const cursor = createCursor(page, clock);

let trimAt = null;
const rel = () => clock() - (trimAt ?? 0);
const flowStarts = {};
const markTrim = () => {
  trimAt = clock();
};
const recordFlow = (name, t) => {
  flowStarts[name] = Math.round(t * 1000) / 1000;
};

let exitCode = 0;
try {
  await page.goto(LIVE_WEB_URL, { waitUntil: "load", timeout: 60000 });
  await runFlows({ page, context, cursor, markTrim, rel, recordFlow, targetS: TARGET_S });
  await cursor.pause(200);
} catch (err) {
  console.error("Recording failed:", err.message);
  exitCode = 1;
}

const videoPath = await page.video()?.path();
await context.close();
await browser.close();
if (exitCode !== 0 || !videoPath) {
  console.error("No clip written. Fix the error above and run again.");
  process.exit(exitCode || 1);
}

// Trim to the trim mark and encode to VP8 webm, which Remotion reads.
const clipStart = trimAt ?? 0;
const clipLen = clock() - clipStart;
const liveWebm = path.join(OUT, "live.webm");
execFileSync("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", "-ss", String(clipStart), "-i", videoPath, "-t", String(Math.min(clipLen, TARGET_S)), "-an", "-c:v", "libvpx", "-b:v", "3M", "-r", "30", liveWebm]);
fs.rmSync(tmpVideoDir, { recursive: true, force: true });

const dur = Number(execFileSync("ffprobe", ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", liveWebm]).toString().trim());
const size = execFileSync("ffprobe", ["-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", liveWebm]).toString().trim().split("x").map(Number);

// Cursor events are shifted to the clip start and kept only inside the clip.
const events = cursor.events
  .map((e) => ({ ...e, t: Math.round((e.t - clipStart) * 1000) / 1000 }))
  .filter((e) => e.t >= 0 && e.t <= dur);
fs.writeFileSync(CURSOR_OUT, JSON.stringify({ viewport: VIEW, source: "playwright", events }, null, 2));

const meta = {
  file: "live.webm",
  present: true,
  duration_s: Math.round(dur * 1000) / 1000,
  width: size[0],
  height: size[1],
  flow_starts: Object.fromEntries(Object.entries(flowStarts).map(([k, v]) => [k, Math.round((v) * 1000) / 1000])),
  note: "Playwright capture on Chromium, 390 x 844 viewport. Not a device or simulator recording.",
};
fs.writeFileSync(path.join(OUT, "live-meta.json"), JSON.stringify(meta, null, 2));

console.log(`wrote ${liveWebm} (${meta.duration_s}s, ${meta.width}x${meta.height})`);
console.log(`wrote ${CURSOR_OUT} (${events.length} pointer events)`);
console.log("flow starts (s):", JSON.stringify(meta.flow_starts));
if (Math.abs(dur - TARGET_S) > 0.5) {
  console.warn(`WARNING: clip is ${dur.toFixed(2)}s, target is ${TARGET_S}s. Adjust the pauses in flows.mjs, or retime the voiceover.`);
}
