#!/usr/bin/env python3
"""Build both final videos: rebuild timeline, mix, captions and Remotion data, render video, mux audio, verify.

Final mode (default) refuses to run unless all of these exist:
  - promo/raw/live-meta.json and promo/raw/live.webm   (the screen recording, made with LIVE_WEB_URL)
  - promo/cursor-path.json                              (the recorded pointer path)
  - promo/links.json with a real appUrl                 (the CTA must not show a placeholder)
  - promo/audio/music/local-forecast.mp3                (the licensed music bed; see audio/music/source.json)
Draft mode (--draft --out-dir DIR) skips those checks and writes only to DIR. Use it to test the pipeline.
Draft output has no music bed and a placeholder for the live clip. It is for review, not for publishing.
Outputs: promo/outputs/final-1080x1350.mp4 and promo/outputs/final-1920x1080.mp4
"""
import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
RM = ROOT / "remotion"
COMPS = {"Vertical1080x1350": "final-1080x1350.mp4", "Landscape1920x1080": "final-1920x1080.mp4"}
MAX_BYTES = 100 * 1024 * 1024


def run(cmd, cwd=None, quiet=False):
    print("$", " ".join(cmd))
    res = subprocess.run(cmd, cwd=cwd, capture_output=quiet, text=True)
    if res.returncode != 0:
        if quiet:
            print(res.stdout, res.stderr, file=sys.stderr)
        raise SystemExit(f"step failed: {' '.join(cmd)}")
    return res


def guard_final() -> list[str]:
    problems = []
    meta = ROOT / "raw" / "live-meta.json"
    if not meta.exists():
        problems.append("promo/raw/live-meta.json is missing: the screen recording has not been made (needs LIVE_WEB_URL)")
    elif not (ROOT / "raw" / json.loads(meta.read_text())["file"]).exists():
        problems.append("promo/raw/live.webm is missing")
    if not (ROOT / "cursor-path.json").exists():
        problems.append("promo/cursor-path.json is missing")
    links = json.loads((ROOT / "links.json").read_text())
    if not links.get("appUrl"):
        problems.append("links.json appUrl is null: the live web URL is needed for the CTA")
    script = json.loads((ROOT / "script.json").read_text())
    if script.get("voice_mode") == "neural" and not (ROOT / "audio" / "vo" / "durations.json").exists():
        problems.append("neural voice-over is missing: audio/vo/durations.json (run build/tts.py)")
    if not (ROOT / "audio" / "music" / "local-forecast.mp3").exists():
        problems.append("promo/audio/music/local-forecast.mp3 is missing: the music bed has not been sourced")
    tl = json.loads((ROOT / "build" / "timeline.json").read_text())
    if tl.get("problems"):
        problems.append("timeline has problems: " + "; ".join(tl["problems"]))
    return problems


def probe(path: pathlib.Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration,size:stream=codec_name,codec_type,width,height,r_frame_rate,pix_fmt,sample_rate,channels",
         "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", action="store_true", help="skip the final checks; for pipeline tests only")
    ap.add_argument("--out-dir", default=None, help="where to write (default: promo/outputs, final mode only)")
    ap.add_argument("--props", default=None, help='Remotion props JSON, e.g. \'{"reducedMotion":true}\'')
    ap.add_argument("--only", choices=list(COMPS), default=None)
    args = ap.parse_args()

    if not args.draft:
        problems = guard_final()
        if problems:
            print("STOP: final render refused.")
            for p in problems:
                print("  -", p)
            return 2
    out_dir = pathlib.Path(args.out_dir) if args.out_dir else ROOT / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    work = out_dir / "_work" if not args.draft else out_dir / "_work"
    work.mkdir(parents=True, exist_ok=True)

    py = sys.executable
    run([py, str(ROOT / "build" / "timeline.py")])
    run([py, str(ROOT / "build" / "mix.py"), *(["--draft"] if args.draft else [])])
    run([py, str(ROOT / "build" / "captions.py")])
    run([py, str(ROOT / "build" / "sync_remotion.py")])
    mix = ROOT / "audio" / "mix.wav"

    results = {}
    for comp, name in COMPS.items():
        if args.only and comp != args.only:
            continue
        video_only = work / f"video-{comp}.mp4"
        cmd = ["npx", "remotion", "render", "src/index.ts", comp, str(video_only), "--codec=h264", "--log=error"]
        if args.props:
            cmd += [f"--props={args.props}"]
        run(cmd, cwd=RM)
        final = out_dir / name
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(video_only), "-i", str(mix),
             "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
             "-shortest", "-movflags", "+faststart", str(final)])
        info = probe(final)
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        a = next(s for s in info["streams"] if s["codec_type"] == "audio")
        dur = float(info["format"]["duration"])
        size = int(info["format"]["size"])
        ok = (v["codec_name"] == "h264" and a["codec_name"] == "aac" and v["r_frame_rate"] == "30/1"
              and abs(dur - 40.0) <= 3.0 and size < MAX_BYTES)
        results[name] = {"video": f"{v['codec_name']} {v['width']}x{v['height']} {v['r_frame_rate']} {v['pix_fmt']}",
                         "audio": f"{a['codec_name']} {a['sample_rate']} Hz {a['channels']} ch", "duration_s": round(dur, 3),
                         "size_mb": round(size / 1024 / 1024, 2), "ok": ok}
        print(name, json.dumps(results[name]))
    print(json.dumps(results, indent=2))
    failed = [k for k, r in results.items() if not r["ok"]]
    if failed:
        print("FAIL:", failed)
        return 1
    shutil.rmtree(work, ignore_errors=True)
    print("render OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
