#!/usr/bin/env python3
"""Write captions.srt, captions.vtt and remotion/src/data/captions.json from script.json and build/timeline.json.

Rules from the brief (Step 8): at most 42 characters per line, two lines per caption, and a reading speed under
17 characters per second. The speed is counted with spaces, the stricter count.
Captions are timed to the beats. The live-beat captions follow the flow starts in timeline.json, which are planned
until the screen recording exists and measured after it.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = json.loads((ROOT / "script.json").read_text(encoding="utf-8"))
TL = json.loads((ROOT / "build" / "timeline.json").read_text(encoding="utf-8"))
OUT_DIR = ROOT / "outputs"
DATA_DIR = ROOT / "remotion" / "src" / "data"
MAX_LINE = 42
MAX_LINES = 2
MAX_CPS = 17.0
IN_DELAY = 0.3   # caption appears this long after its beat starts, so it does not pop with the cut
OUT_MARGIN = 0.3  # and leaves this long before the beat ends
MIN_DUR = 1.0


def split_lines(text: str) -> list[str]:
    if len(text) <= MAX_LINE:
        return [text]
    # break after a sentence end or comma, the one nearest the middle that keeps both lines within MAX_LINE
    cuts = [i + 1 for i, ch in enumerate(text[:-1]) if ch in ".,?" and text[i + 1] == " "]
    good = [i for i in cuts if i <= MAX_LINE and len(text) - i - 1 <= MAX_LINE]
    if good:
        best = min(good, key=lambda i: abs(i - len(text) / 2))
    else:
        spaces = [i for i, ch in enumerate(text) if ch == " " and i <= MAX_LINE and len(text) - i - 1 <= MAX_LINE]
        if not spaces:
            return [text]  # reported as a problem by the caller
        best = min(spaces, key=lambda i: abs(i - len(text) / 2))
    return [text[:best].strip(), text[best:].strip()]


def srt_time(s: float, sep: str) -> str:
    ms = int(round(s * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    sec, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{sec:02d}{sep}{ms:03d}"


def cue(cid: str, start: float, end: float, text: str, problems: list[str]) -> dict:
    lines = split_lines(text)
    duration = end - start
    cps = len(text) / max(duration, 0.001)
    for line in lines:
        if len(line) > MAX_LINE:
            problems.append(f"{cid}: line over {MAX_LINE} characters: {line!r}")
    if len(lines) > MAX_LINES:
        problems.append(f"{cid}: more than {MAX_LINES} lines")
    if cps >= MAX_CPS:
        problems.append(f"{cid}: reading speed {cps:.1f} characters per second is not under {MAX_CPS}")
    if duration < MIN_DUR:
        problems.append(f"{cid}: on screen for only {duration:.2f} s (minimum {MIN_DUR} s)")
    return {"id": cid, "start": round(start, 3), "end": round(end, 3), "lines": lines, "text": text, "cps": round(cps, 2)}


READ_CPS = 16.0  # neural mode: a caption stays up at least len(text) / READ_CPS seconds, so it reads under the limit
VO_CAPTION_TAIL = 0.2  # neural mode: the caption stays this long after its line ends


def main() -> int:
    problems: list[str] = []
    beats = {b["id"]: b for b in TL["beats"]}
    neural = TL.get("voice_mode") == "neural"
    vo_by_id = {v["id"]: v for v in TL.get("vo", [])}
    cues = []
    for sb in SCRIPT["beats"]:
        tb = beats[sb["id"]]
        if sb["id"] == "b3_live":
            starts = TL["flow_starts_s"]
            for i, flow in enumerate(sb["flows"]):
                cid = f"live_{flow['id']}"
                window_end = tb["start"] + (starts[i + 1] if i + 1 < len(starts) else tb["duration_s"]) - OUT_MARGIN
                if neural:
                    v = vo_by_id.get(cid)
                    if v is None:
                        problems.append(f"{cid}: no narration line in timeline.json")
                        continue
                    start = v["start"]
                    end = min(window_end, max(v["end"] + VO_CAPTION_TAIL, v["start"] + len(flow["caption"]) / READ_CPS))
                else:
                    start = tb["start"] + starts[i] + IN_DELAY
                    end = window_end
                cues.append(cue(cid, start, end, flow["caption"], problems))
        else:
            window_end = tb["end"] - OUT_MARGIN
            if neural:
                v = vo_by_id.get(sb["id"])
                if v is None:
                    problems.append(f"{sb['id']}: no narration line in timeline.json")
                    continue
                start = v["start"]
                end = min(window_end, max(v["end"] + VO_CAPTION_TAIL, v["start"] + len(sb["caption"]) / READ_CPS))
            else:
                start = tb["start"] + IN_DELAY
                end = window_end
            cues.append(cue(sb["id"], start, end, sb["caption"], problems))

    for a, b in zip(cues, cues[1:]):
        if a["end"] > b["start"]:
            problems.append(f"{a['id']} overlaps {b['id']}")

    srt, vtt = [], ["WEBVTT", ""]
    for i, c in enumerate(cues, 1):
        body = "\n".join(c["lines"])
        srt.append(f"{i}\n{srt_time(c['start'], ',')} --> {srt_time(c['end'], ',')}\n{body}\n")
        vtt.append(f"{c['id']}\n{srt_time(c['start'], '.')} --> {srt_time(c['end'], '.')}\n{body}\n")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "captions.srt").write_text("\n".join(srt), encoding="utf-8")
    (OUT_DIR / "captions.vtt").write_text("\n".join(vtt), encoding="utf-8")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "captions.json").write_text(
        json.dumps({"cues": [{"id": c["id"], "start": c["start"], "end": c["end"], "lines": c["lines"]} for c in cues]},
                   indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    for c in cues:
        print(f"{c['id']:<12} {c['start']:6.2f}-{c['end']:6.2f}  {c['cps']:5.2f} cps  {' | '.join(c['lines'])}")
    if problems:
        print("PROBLEMS:")
        for p in problems:
            print("  -", p)
        return 1
    print(f"captions OK: {len(cues)} cues written to outputs/captions.srt and captions.vtt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
