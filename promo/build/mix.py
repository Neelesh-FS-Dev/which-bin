#!/usr/bin/env python3
"""Mix the narration, the sound effects and the music bed onto the timeline.

Neural mode (script.json voice_mode "neural"). Levels, loudest first:
  - narration: loudness-normalised to -16 LUFS integrated, true peak -3 dBTP
  - sound effects: peak-normalised to -12 dBFS (sfx_prepare.py), so they sit under the voice
  - music bed: loudness-normalised to -22 LUFS, faded in over 1 s and out over 2 s, and ducked by 10 dB
    (to about -32 LUFS) while any narration line plays, with 0.15 s ramps
A limiter holds the peak at -1.4 dBFS. Captions-only mode keeps the same effects and music, with no narration.
Output: promo/audio/mix.wav (48 kHz, stereo, 16-bit). Re-run whenever timeline.json changes.

Final mode needs promo/audio/music/local-forecast.mp3 (its licence is in audio/music/source.json).
--draft allows a mix without the music bed, for review only. Its output must not be used as a final audio track.
"""
import argparse
import json
import pathlib
import shlex
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
TL = json.loads((ROOT / "build" / "timeline.json").read_text(encoding="utf-8"))
OUT = ROOT / "audio" / "mix.wav"
MUSIC = ROOT / "audio" / "music" / "local-forecast.mp3"
TOTAL = TL["total_s"]
SFX_FILES = {"whoosh": ROOT / "sfx" / "whoosh.wav", "click": ROOT / "sfx" / "click.wav",
             "rise": ROOT / "sfx" / "rise.wav", "chime": ROOT / "sfx" / "chime.wav"}
VOICE_LUFS = -16.0
MUSIC_LUFS = -22.0
DUCK_DB = -10.0          # music drops from -22 to about -32 LUFS while narration plays
DUCK_RAMP_S = 0.15
FADE_IN_S = 1.0
FADE_OUT_S = 2.0
NEURAL = TL.get("voice_mode") == "neural"


def run(cmd):
    print("$", " ".join(shlex.quote(c) for c in cmd)[:300], "...")
    subprocess.run(cmd, check=True)


def duck_expression(spans: list[tuple[float, float]]) -> str:
    """Music gain as an ffmpeg expression: 1 normally, the ducked level inside each span, with short ramps."""
    depth = 1.0 - 10 ** (DUCK_DB / 20.0)
    terms = []
    for a, b in spans:
        terms.append(f"clip((t-{a - DUCK_RAMP_S:.3f})/{DUCK_RAMP_S},0,1)-clip((t-{b:.3f})/{DUCK_RAMP_S},0,1)")
    if not terms:
        return "1"
    return f"1-{depth:.5f}*({'+'.join(terms)})"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", action="store_true", help="allow a mix without the music bed (review only)")
    args = ap.parse_args()
    if not MUSIC.exists() and not args.draft:
        print(f"STOP: {MUSIC.relative_to(ROOT)} is missing. The final mix needs a licensed music bed. Use --draft to review without it.")
        return 2
    if NEURAL and not TL.get("vo"):
        print("STOP: neural mode, but timeline.json has no narration lines. Run build/tts.py, then build/timeline.py.")
        return 2

    inputs, filters = [], []
    labels_voice, labels_sfx = [], []
    idx = 0

    # narration bus
    if NEURAL:
        for v in TL["vo"]:
            path = ROOT / "audio" / "vo" / f"{v['id']}.mp3"
            inputs += ["-i", str(path)]
            delay_ms = int(round(v["start"] * 1000))
            filters.append(f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,adelay={delay_ms}|{delay_ms},"
                           f"apad=whole_dur={TOTAL}[v{idx}]")
            labels_voice.append(f"[v{idx}]")
            idx += 1
        if labels_voice:
            filters.append("".join(labels_voice) + f"amix=inputs={len(labels_voice)}:normalize=0:duration=longest[vraw]")
            filters.append(f"[vraw]loudnorm=I={VOICE_LUFS}:TP=-3:LRA=11[vo]")

    # music bed, ducked under the narration
    music_labels = []
    if MUSIC.exists():
        inputs += ["-i", str(MUSIC)]
        spans = [(v["start"], v["end"]) for v in TL.get("vo", [])]
        expr = duck_expression(spans)
        filters.append(
            f"[{idx}:a]atrim=0:{TOTAL},asetpts=N/SR/TB,aformat=sample_rates=48000:channel_layouts=stereo,"
            f"loudnorm=I={MUSIC_LUFS}:TP=-3:LRA=11,afade=t=in:st=0:d={FADE_IN_S},"
            f"afade=t=out:st={TOTAL - FADE_OUT_S}:d={FADE_OUT_S},"
            f"volume=volume='{expr}':eval=frame[m]")
        music_labels.append("[m]")
        idx += 1

    # sound effects, each on its exact frame
    for cue in TL["sfx_cues"]:
        inputs += ["-i", str(SFX_FILES[cue["sfx"]])]
        delay_ms = int(round(cue["t"] * 1000))
        filters.append(f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,adelay={delay_ms}|{delay_ms},"
                       f"apad=whole_dur={TOTAL}[s{idx}]")
        labels_sfx.append(f"[s{idx}]")
        idx += 1
    if labels_sfx:
        filters.append("".join(labels_sfx) + f"amix=inputs={len(labels_sfx)}:normalize=0:duration=longest[sfx]")

    # sum: narration (if any), effects, music
    parts = (["[vo]"] if NEURAL and labels_voice else []) + (["[sfx]"] if labels_sfx else []) + music_labels
    filters.append("".join(parts) + f"amix=inputs={len(parts)}:normalize=0:duration=longest[sum]")
    # level=disabled stops the limiter adding make-up gain, which pushed peaks over the ceiling in testing.
    filters.append(f"[sum]alimiter=limit=0.85:attack=1:release=50:level=disabled,atrim=0:{TOTAL}[out]")

    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *inputs,
           "-filter_complex", ";".join(filters), "-map", "[out]", "-ar", "48000", "-ac", "2",
           "-c:a", "pcm_s16le", str(OUT)]
    run(cmd)

    vd = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(OUT), "-af", "volumedetect", "-f", "null", "-"],
                        capture_output=True, text=True).stderr
    peak = next(l.split("max_volume:")[1].strip() for l in vd.splitlines() if "max_volume" in l)
    mean = next(l.split("mean_volume:")[1].strip() for l in vd.splitlines() if "mean_volume" in l)
    dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(OUT)],
                         capture_output=True, text=True).stdout.strip()
    bed = "with narration and music bed" if (NEURAL and MUSIC.exists()) else (
        "with music bed, no narration" if MUSIC.exists() else "DRAFT: no music bed")
    print(f"mix ({bed}): {OUT.relative_to(ROOT)} duration {float(dur):.2f}s, peak {peak}, mean {mean}")
    if float(peak.split()[0]) > -1.0:
        print("FAIL: peak above -1 dBFS")
        return 1
    print("mix OK (peak at or below -1 dBFS)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
