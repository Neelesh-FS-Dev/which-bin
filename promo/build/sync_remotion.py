#!/usr/bin/env python3
"""Copy the measured build outputs into the Remotion project (remotion/src/data and remotion/public).

Sources: build/timeline.json, outputs/captions.json (from captions.py), links.json, raw/live-meta.json,
cursor-path.json. Nothing is typed by hand here. Run after timeline.py, captions.py, and after each recording.
"""
import json
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
RM = ROOT / "remotion"
DATA = RM / "src" / "data"
PUB = RM / "public"
DATA.mkdir(parents=True, exist_ok=True)
(PUB / "raw").mkdir(parents=True, exist_ok=True)


def main() -> int:
    shutil.copy(ROOT / "build" / "timeline.json", DATA / "timeline.json")
    shutil.copy(ROOT / "links.json", DATA / "links.json")

    live_meta_src = ROOT / "raw" / "live-meta.json"
    if live_meta_src.exists():
        meta = json.loads(live_meta_src.read_text(encoding="utf-8"))
        clip = ROOT / "raw" / meta["file"]
        if not clip.exists():
            print(f"FAIL: live-meta.json names {meta['file']} but the file is missing", file=sys.stderr)
            return 1
        shutil.copy(clip, PUB / "raw" / meta["file"])
        meta["present"] = True
    else:
        meta = {"present": False}
    (DATA / "live-meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    cursor_src = ROOT / "cursor-path.json"
    if cursor_src.exists():
        shutil.copy(cursor_src, DATA / "cursor-path.json")
    else:
        (DATA / "cursor-path.json").write_text(json.dumps({"viewport": {"width": 390, "height": 844}, "events": []}), encoding="utf-8")

    captions = ROOT / "remotion" / "src" / "data" / "captions.json"
    if not captions.exists():
        print("FAIL: run build/captions.py first", file=sys.stderr)
        return 1
    print(f"synced: timeline, captions, links, live-meta (present={meta['present']}), cursor-path ({'recorded' if cursor_src.exists() else 'none yet'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
