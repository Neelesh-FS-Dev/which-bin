#!/usr/bin/env python3
"""Generate the English narration with edge-tts, one file per caption line, then measure each with ffprobe.

Source: promo/script.json. Each narrated line is the caption text of a beat or of a live-app flow, so the voice and the
on-screen captions say the same thing. Voice and rate come from script.json "voice" (en-US-AndrewMultilingualNeural, -5%).
Writes promo/audio/vo/<id>.mp3 and promo/audio/vo/durations.json.

If edge-tts fails after five attempts, this script exits with code 3. The build then has to switch to captions-only,
and that switch must be reported to the user. It does not fall back silently.
Run with the promo venv: promo/.venv/bin/python promo/build/tts.py
"""
import asyncio
import json
import pathlib
import subprocess
import sys

import edge_tts

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = json.loads((ROOT / "script.json").read_text(encoding="utf-8"))
OUT = ROOT / "audio" / "vo"
OUT.mkdir(parents=True, exist_ok=True)
VOICE = SCRIPT["voice"]["name"]
RATE = SCRIPT["voice"]["rate"]
ATTEMPTS = 5


def probe(path: pathlib.Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def narrated_lines():
    """(id, beat id, text) for every caption that is spoken: each beat's caption, and each live flow's caption."""
    for beat in SCRIPT["beats"]:
        if beat["id"] == "b3_live":
            for flow in beat["flows"]:
                yield f"live_{flow['id']}", beat["id"], flow["caption"]
        else:
            yield beat["id"], beat["id"], beat["caption"]


async def synth(line_id: str, text: str) -> pathlib.Path:
    """edge-tts sometimes drops the socket before audio starts (transient, seen as close 1006). Retry with backoff."""
    path = OUT / f"{line_id}.mp3"
    last_err: Exception | None = None
    for attempt in range(1, ATTEMPTS + 1):
        try:
            comm = edge_tts.Communicate(text, VOICE, rate=RATE)
            await comm.save(str(path))
            if path.stat().st_size > 1000:
                return path
            last_err = RuntimeError("empty audio")
        except Exception as err:  # noqa: BLE001 - re-raised after the last attempt
            last_err = err
        print(f"  retry {attempt} for {line_id}: {last_err}", file=sys.stderr)
        await asyncio.sleep(2 * attempt)
    raise RuntimeError(f"edge-tts failed for {line_id} after {ATTEMPTS} attempts: {last_err}")


async def main() -> int:
    results = {}
    try:
        for line_id, beat_id, text in narrated_lines():
            path = await synth(line_id, text)
            dur = probe(path)
            results[line_id] = {
                "beat": beat_id,
                "file": str(path.relative_to(ROOT)),
                "text": text,
                "duration_s": round(dur, 3),
                "chars": len(text),
            }
            print(f"{line_id:<12} {dur:6.2f}s  {text}")
    except RuntimeError as err:
        print(f"STOP: {err}", file=sys.stderr)
        print("Neural voice-over failed. Switch the build to captions-only (script.json voice_mode) and tell the user.", file=sys.stderr)
        return 3
    (OUT / "durations.json").write_text(
        json.dumps({"voice": VOICE, "rate": RATE, "lines": results}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {len(results)} lines with {VOICE} at {RATE}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
