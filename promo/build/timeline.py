#!/usr/bin/env python3
"""Build build/timeline.json from script.json.

Each beat's length is its hold in script.json, the minimum on-screen time the visual needs. Beats start on frame
boundaries (30 fps). The live-app beat (b3) is 19.0 s until a recording exists. After the recording, its length is
the clip length in promo/raw/live-meta.json, and its flow starts are the measured ones there.
Until then the flow starts are the planned values in script.json, and timeline.json says so.

Neural mode (script.json voice_mode "neural"): each narration line starts VO_LEAD seconds after its beat (or flow)
starts. Its length is measured in audio/vo/durations.json (written by tts.py). A line that does not finish VO_TAIL
seconds before its beat or next flow ends is reported as a problem. The holds are not changed silently.

Sound cues land on frames: rise on the logo, whoosh on the first frame of each whip-pan cut, chime on the end card,
and a click on each recorded click (from promo/cursor-path.json).
"""
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = json.loads((ROOT / "script.json").read_text(encoding="utf-8"))
LIVE_META = pathlib.Path(os.environ.get("LIVE_META", ROOT / "raw" / "live-meta.json"))
CURSOR_PATH = pathlib.Path(os.environ.get("CURSOR_PATH", ROOT / "cursor-path.json"))
VO_DURATIONS = ROOT / "audio" / "vo" / "durations.json"
FPS = 30
WHIP_BEATS = {"b2_hook", "b3_live", "b4_features", "b5_built"}  # whip-pan cuts, each with a whoosh
END_CHIME_DELAY_S = 0.2  # the chime starts just after the end card's fade begins
VO_LEAD = 0.3   # narration starts this long after its beat or flow starts
VO_TAIL = 0.3   # narration must end this long before its beat or next flow ends


def frame(t: float) -> float:
    return round(round(t * FPS) / FPS, 3)


def main() -> int:
    problems = []
    voice_mode = SCRIPT["voice_mode"]
    beats_spec = {b["id"]: b for b in SCRIPT["beats"]}
    holds = {bid: float(b["hold_s"]) for bid, b in beats_spec.items()}
    live = beats_spec["b3_live"]
    flow_starts = [float(f["planned_start_s"]) for f in live["flows"]]
    live_source = "planned (no raw/live-meta.json yet)"
    flow_source = "planned (script.json, not measured)"

    if LIVE_META.exists():
        meta = json.loads(LIVE_META.read_text(encoding="utf-8"))
        holds["b3_live"] = float(meta["duration_s"])
        fs = meta.get("flow_starts", {})
        if all(k in fs for k in ("A", "B", "C")):
            flow_starts = [float(fs["A"]), float(fs["B"]), float(fs["C"])]
            flow_source = "measured (raw/live-meta.json)"
        else:
            problems.append("live-meta.json has no A, B and C flow starts")
        live_source = "recording"

    order = [b["id"] for b in SCRIPT["beats"]]
    beats = []
    t = 0.0
    for bid in order:
        hold = frame(holds[bid])
        beats.append({"id": bid, "start": frame(t), "end": frame(t + hold), "duration_s": hold})
        t += hold
    total = frame(t)
    target = float(SCRIPT["target_s"])
    if abs(total - target) > 3.0:
        problems.append(f"total {total}s differs from target {target}s by more than 3 s")

    by_id = {b["id"]: b for b in beats}
    live_beat = by_id["b3_live"]
    if not (flow_starts == sorted(flow_starts) and len(set(flow_starts)) == 3 and flow_starts[0] == 0.0):
        problems.append(f"flow starts must start at 0 and increase: {flow_starts}")
    if flow_starts[-1] > live_beat["duration_s"] - 1.0:
        problems.append(f"flow C starts at {flow_starts[-1]:.2f}s, less than 1 s before the live beat ends")

    # narration: one line per caption, placed after its beat or flow starts
    vo = []
    if voice_mode == "neural":
        if not VO_DURATIONS.exists():
            problems.append("audio/vo/durations.json is missing: run build/tts.py (neural mode)")
        else:
            measured = json.loads(VO_DURATIONS.read_text(encoding="utf-8"))["lines"]
            slots = []  # (line id, start, window end)
            for bid in order:
                if bid == "b3_live":
                    for i, flow in enumerate(live["flows"]):
                        start = live_beat["start"] + flow_starts[i]
                        end = live_beat["start"] + (flow_starts[i + 1] if i + 1 < len(flow_starts) else live_beat["duration_s"])
                        slots.append((f"live_{flow['id']}", start + VO_LEAD, end - VO_TAIL))
                else:
                    slots.append((bid, by_id[bid]["start"] + VO_LEAD, by_id[bid]["end"] - VO_TAIL))
            for line_id, start, window_end in slots:
                if line_id not in measured:
                    problems.append(f"{line_id} has no measured narration")
                    continue
                dur = measured[line_id]["duration_s"]
                end = start + dur
                vo.append({"id": line_id, "start": frame(start), "end": frame(end), "duration_s": dur,
                           "text": measured[line_id]["text"]})
                if end > window_end:
                    problems.append(f"{line_id} narration ends at {end:.2f}s, after its window closes at {window_end:.2f}s")
            for a, b in zip(vo, vo[1:]):
                if a["end"] > b["start"]:
                    problems.append(f"narration {a['id']} overlaps {b['id']}")

    # sound cues
    cues = []
    for bid in WHIP_BEATS:
        cues.append({"sfx": "whoosh", "t": by_id[bid]["start"]})
    cues.append({"sfx": "rise", "t": beats[0]["start"]})
    cues.append({"sfx": "chime", "t": frame(beats[-1]["start"] + END_CHIME_DELAY_S)})
    if CURSOR_PATH.exists() and LIVE_META.exists():
        events = json.loads(CURSOR_PATH.read_text(encoding="utf-8"))["events"]
        for ev in events:
            if ev["type"] == "click":
                cues.append({"sfx": "click", "t": frame(live_beat["start"] + ev["t"])})
    for c in cues:
        c["t"] = frame(c["t"])
    cues.sort(key=lambda c: c["t"])

    out = {
        "total_s": total,
        "target_s": target,
        "fps": FPS,
        "voice_mode": voice_mode,
        "voice": SCRIPT.get("voice"),
        "live_beat_source": live_source,
        "flow_starts_s": flow_starts,
        "flow_starts_source": flow_source,
        "beats": beats,
        "vo": vo,
        "sfx_cues": cues,
        "problems": problems,
    }
    (ROOT / "build" / "timeline.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    for b in beats:
        print(f"{b['id']:<12} {b['start']:6.2f} -> {b['end']:6.2f}  ({b['duration_s']:.2f}s)")
    for v in vo:
        print(f"    VO {v['id']:<12} {v['start']:6.2f} -> {v['end']:6.2f}  ({v['duration_s']:.2f}s)")
    print(f"live flows ({flow_source}): " + ", ".join(f"{f['id']} {s:.2f}s" for f, s in zip(live["flows"], flow_starts)))
    print("sound cues: " + ", ".join(f"{c['sfx']}@{c['t']:.2f}" for c in cues))
    print(f"total {total:.2f}s (target {target}s, diff {total - target:+.2f}s)")
    if problems:
        print("PROBLEMS:")
        for p in problems:
            print("  -", p)
        return 1
    print("timeline OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
