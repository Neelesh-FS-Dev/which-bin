#!/usr/bin/env python3
"""Download the sound effects listed in promo/sfx/sources.json and write the 48 kHz stereo WAVs the mix uses.

Each source is trimmed to its use length, given a fade-out, and peak-normalised to -6 dBFS so the effects sit
above the music bed. Originals are kept in promo/sfx/src/ with their provenance in sources.json.
Run again after editing sources.json. Network is needed only for a source that is not yet downloaded.
"""
import json
import pathlib
import subprocess
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
SFX = ROOT / "sfx"
SRC = SFX / "src"
PEAK_TARGET_DB = -12.0


def peak_db(path: pathlib.Path) -> float:
    out = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    line = next(l for l in out.splitlines() if "max_volume" in l)
    return float(line.split("max_volume:")[1].split()[0])


def main() -> int:
    spec = json.loads((SFX / "sources.json").read_text(encoding="utf-8"))
    SRC.mkdir(parents=True, exist_ok=True)
    for name, s in spec.items():
        if name.startswith("_"):
            continue
        src = SRC / f"{name}-{pathlib.Path(s['preview_url']).name}"
        if not src.exists():
            req = urllib.request.Request(s["preview_url"], headers={"User-Agent": "which-bin-promo-build/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                src.write_bytes(r.read())
        out = SFX / s["file"]
        tmp = SRC / f"{name}-trim.wav"
        fade = s["fade_out_s"]
        af = [f"atrim=0:{s['use_s']}", "asetpts=N/SR/TB"]
        if fade > 0:
            af.append(f"afade=t=out:st={s['use_s'] - fade:.3f}:d={fade:.3f}")
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-af", ",".join(af),
                        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(tmp)], check=True)
        gain = PEAK_TARGET_DB - peak_db(tmp)
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(tmp),
                        "-af", f"volume={gain:.2f}dB", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out)], check=True)
        tmp.unlink()
        print(f"{name:<6} -> {out.relative_to(ROOT)}  {s['use_s']:.2f}s  gain {gain:+.1f} dB  peak {peak_db(out):.1f} dBFS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
