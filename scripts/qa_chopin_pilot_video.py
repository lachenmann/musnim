"""Technical QA + dynamic ff/p contrast verification for the Chopin 720p30 pilot MP4."""
from __future__ import annotations

import array
import math
from pathlib import Path
import subprocess
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from musnim.video_qa import VideoQAError, assess_media, inspect_with_ffprobe

ROOT = Path(__file__).resolve().parents[1]
MOVIE = (
    ROOT
    / "media"
    / "videos"
    / "chopin_op28_20_pilot"
    / "720p30"
    / "ChopinPrelude20PilotDemo.mp4"
)


def measure_segment_rms(mp4: Path, start_s: float, duration_s: float) -> float:
    """Decode a mono PCM window from the final MP4 via ffmpeg and return its RMS."""
    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", f"{start_s:.3f}", "-t", f"{duration_s:.3f}",
        "-i", str(mp4),
        "-ac", "1", "-ar", "44100", "-f", "s16le", "-",
    ]
    raw = subprocess.check_output(cmd)
    samples = array.array("h")
    samples.frombytes(raw)
    if not samples:
        raise RuntimeError(f"Sin muestras PCM en [{start_s}, {start_s + duration_s}]")
    mean_sq = sum(s * s for s in samples) / len(samples)
    return math.sqrt(mean_sq)


def main() -> None:
    try:
        result = assess_media(
            inspect_with_ffprobe(MOVIE),
            expected_duration=25.0,
            tolerance=4.0,
        )
    except VideoQAError as error:
        raise SystemExit(f"CHOPIN PILOT 720p30 QA ERROR: {error}") from error

    if result["width"] < 1280 or result["height"] < 720:
        raise SystemExit(
            f"Resolución esperada >= 1280x720, obtenida {result['width']}x{result['height']}"
        )
    if result["fps"] < 29.5:
        raise SystemExit(f"FPS esperado 30.0, obtenido {result['fps']}")

    # At 54 BPM: intro ~1.45s; mm. 1-3 (ff) span ~1.5s..14.8s; m. 5 (p) spans ~19.2s..23.6s.
    rms_ff = measure_segment_rms(MOVIE, start_s=2.0, duration_s=10.0)
    rms_p = measure_segment_rms(MOVIE, start_s=19.5, duration_s=3.8)
    ratio = rms_ff / rms_p if rms_p > 0 else 0.0
    if ratio < 1.8:
        raise SystemExit(
            f"Contraste dinámico ff/p insuficiente en el MP4 final: "
            f"ff={rms_ff:.1f}, p={rms_p:.1f}, ratio={ratio:.2f}x"
        )

    print("MP4:", MOVIE)
    print("Duración:", result["duration_seconds"], "s")
    print("Resolución:", f"{result['width']}x{result['height']}@{result['fps']}fps")
    print("Video:", result["video_codec"], "Audio:", result["audio_codec"])
    print(f"Dinámica RMS: ff={rms_ff:.1f} vs p={rms_p:.1f} (ratio={ratio:.2f}x)")
    print("OK: piloto 720p30 Chopin aprobado (video, audio, 30fps y contraste ff/p).")


if __name__ == "__main__":
    main()
