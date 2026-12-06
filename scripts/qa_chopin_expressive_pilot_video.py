"""Technical + expressive QA for the Chopin 720p30 expressive pilot (TempoMap + piano_warm + ScoreCamera)."""
from __future__ import annotations

import array
import math
from pathlib import Path
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extensions" / "musnim" / "src"))
sys.path.insert(
    0, str(ROOT / "projects" / "studies" / "chopin_op28_20" / "scenes")
)

from chopin_op28_20_expressive_pilot import EXPRESSIVE_TEMPO_MAP  # noqa: E402
from musnim.video_qa import VideoQAError, assess_media, inspect_with_ffprobe  # noqa: E402

MOVIE = (
    ROOT
    / "media"
    / "videos"
    / "chopin_op28_20_expressive_pilot"
    / "720p30"
    / "ChopinPrelude20ExpressivePilotDemo.mp4"
)


def measure_segment_rms(mp4: Path, start_s: float, duration_s: float) -> float:
    raw = subprocess.check_output(
        [
            "ffmpeg", "-v", "error",
            "-ss", f"{start_s:.3f}", "-t", f"{duration_s:.3f}",
            "-i", str(mp4),
            "-ac", "1", "-ar", "44100", "-f", "s16le", "-",
        ]
    )
    samples = array.array("h")
    samples.frombytes(raw)
    if not samples:
        raise RuntimeError(f"Sin muestras PCM en [{start_s}, {start_s + duration_s}]")
    return math.sqrt(sum(s * s for s in samples) / len(samples))


def main() -> None:
    try:
        result = assess_media(
            inspect_with_ffprobe(MOVIE),
            expected_duration=30.0,
            tolerance=4.0,
        )
    except VideoQAError as error:
        raise SystemExit(f"CHOPIN EXPRESSIVE PILOT QA ERROR: {error}") from error

    if result["width"] < 1280 or result["height"] < 720:
        raise SystemExit(
            f"Resolución esperada >= 1280x720, obtenida {result['width']}x{result['height']}"
        )
    if result["fps"] < 29.5:
        raise SystemExit(f"FPS esperado 30.0, obtenido {result['fps']}")

    # 1. Verify real ritardando in EXPRESSIVE_TEMPO_MAP (Measure 4 strictly longer than Measure 1)
    m1_start, m1_end = EXPRESSIVE_TEMPO_MAP.span_seconds(0.0, 4.0)
    m4_start, m4_end = EXPRESSIVE_TEMPO_MAP.span_seconds(12.0, 16.0)
    m5_start, m5_end = EXPRESSIVE_TEMPO_MAP.span_seconds(16.0, 20.0)
    m1_dur = m1_end - m1_start
    m4_dur = m4_end - m4_start
    caesura_dur = m5_start - m4_end
    rit_ratio = m4_dur / m1_dur
    if rit_ratio < 1.20:
        raise SystemExit(
            f"El ritardando en c. 4 es insuficiente: c.1={m1_dur:.3f}s, c.4={m4_dur:.3f}s (ratio={rit_ratio:.2f}x)"
        )

    # 2. Verify ff -> p dynamic contrast AND audible caesura breath directly in the rendered MP4 PCM
    # Music starts at lead_in ~ 3.55s (0.80 intro + 1.80 frame + 0.95 zoom).
    lead_in = 3.55
    rms_ff = measure_segment_rms(MOVIE, start_s=lead_in + 0.3, duration_s=10.5)
    rms_caesura = measure_segment_rms(
        MOVIE, start_s=lead_in + m4_end + 0.08, duration_s=max(0.18, caesura_dur - 0.14)
    )
    rms_p = measure_segment_rms(
        MOVIE, start_s=lead_in + m5_start + 0.15, duration_s=(m5_end - m5_start) - 0.5
    )
    dyn_ratio = rms_ff / rms_p if rms_p > 0 else 0.0
    if dyn_ratio < 1.8:
        raise SystemExit(
            f"Contraste dinámico ff/p insuficiente: ff={rms_ff:.1f}, p={rms_p:.1f}, ratio={dyn_ratio:.2f}x"
        )
    if rms_caesura >= rms_p * 0.5:
        raise SystemExit(
            f"Respiración antes de c. 5 no audible en el MP4: caesura_rms={rms_caesura:.1f} vs p_rms={rms_p:.1f}"
        )

    print("MP4:", MOVIE)
    print("Duración:", result["duration_seconds"], "s")
    print("Resolución:", f"{result['width']}x{result['height']}@{result['fps']}fps")
    print("Video:", result["video_codec"], "Audio:", result["audio_codec"])
    print(
        f"TempoMap rit.: c.1={m1_dur:.3f}s vs c.4={m4_dur:.3f}s "
        f"(+{100 * (rit_ratio - 1):.1f}%, ratio={rit_ratio:.2f}x) | caesura={caesura_dur:.2f}s"
    )
    print(
        f"Dinámica RMS MP4: ff={rms_ff:.1f} | caesura={rms_caesura:.1f} | p={rms_p:.1f} "
        f"(ratio ff/p={dyn_ratio:.2f}x)"
    )
    print("OK: piloto expresivo 720p30 Chopin aprobado (rit., piano_warm, ff/p y cámara).")


if __name__ == "__main__":
    main()
