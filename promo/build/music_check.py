#!/usr/bin/env python3
"""Measure a music candidate: duration, estimated tempo (BPM), and level.

Tempo is an estimate: spectral-flux onset envelope, then the autocorrelation peak between 70 and 180 BPM.
It is not a listening test. Use it to rule tracks in or out, not to certify a tempo.
Usage: music_check.py FILE [FILE ...]
"""
import subprocess
import sys

import numpy as np

SR = 11025
HOP = 256
WIN = 1024


def decode(path: str) -> np.ndarray:
    raw = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
        capture_output=True, check=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.float32).astype(np.float64)


def onset_envelope(x: np.ndarray) -> np.ndarray:
    n = (len(x) - WIN) // HOP
    frames = np.lib.stride_tricks.sliding_window_view(x, WIN)[::HOP][:n]
    mag = np.abs(np.fft.rfft(frames * np.hanning(WIN), axis=1))
    logmag = np.log1p(mag * 100.0)
    flux = np.maximum(np.diff(logmag, axis=0), 0.0).sum(axis=1)
    return flux - flux.mean()


def estimate_bpm(env: np.ndarray) -> tuple[float, float]:
    fps = SR / HOP
    ac = np.correlate(env, env, mode="full")[len(env) - 1:]
    ac = ac / (ac[0] + 1e-12)
    lo = int(fps * 60 / 180)
    hi = int(fps * 60 / 70)
    lag = lo + int(np.argmax(ac[lo:hi + 1]))
    return 60.0 * fps / lag, float(ac[lag])


def level(path: str) -> str:
    out = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af", "volumedetect", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    mean = next(line.split("mean_volume:")[1].strip() for line in out.splitlines() if "mean_volume" in line)
    peak = next(line.split("max_volume:")[1].strip() for line in out.splitlines() if "max_volume" in line)
    return f"mean {mean}, peak {peak}"


def main() -> int:
    for path in sys.argv[1:]:
        x = decode(path)
        dur = len(x) / SR
        bpm, strength = estimate_bpm(onset_envelope(x))
        print(f"{path}\n  duration {dur:.1f} s | est. tempo {bpm:.1f} BPM (strength {strength:.2f}) | {level(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
