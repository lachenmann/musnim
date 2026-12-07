"""Technical + Presto QA for the Scarlatti K. 141 720p60 stress-test pilot."""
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
    0, str(ROOT / "projects" / "studies" / "scarlatti_k141" / "scenes")
)

from scarlatti_k141_presto_demo import PRESTO_TEMPO_MAP  # noqa: E402
from musnim.video_qa import VideoQAError, assess_media, inspect_with_ffprobe  # noqa: E402

MOVIE = (
    ROOT
    / "media"
    / "videos"
    / "scarlatti_k141_presto_demo"
    / "720p60"
    / "ScarlattiK141PrestoDemo.mp4"
)


def decode_pcm_segment(mp4: Path, start_s: float, duration_s: float) -> list[float]:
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
    return [s / 32768.0 for s in samples]


def main() -> int:
    expected_music = PRESTO_TEMPO_MAP.beat_to_seconds(27.0)
    # 0.65 title + 1.35 frame + 0.50 zoom + music + 0.20 playhead fade + 0.65 reset + 0.85 hold
    expected_total = 2.50 + expected_music + 1.70

    try:
        result = assess_media(
            inspect_with_ffprobe(MOVIE),
            expected_duration=expected_total,
            tolerance=2.0,
        )
    except VideoQAError as error:
        raise SystemExit(f"SCARLATTI K.141 QA ERROR: {error}") from error

    if result["width"] < 1280 or result["height"] < 720:
        raise SystemExit(
            f"Resolución esperada >= 1280x720, obtenida {result['width']}x{result['height']}"
        )
    if result["fps"] < 59.5:
        raise SystemExit(f"FPS esperado 60.0, obtenido {result['fps']}")

    # Inspect full rendered audio PCM for clean level, zero clipping, near-zero DC, and f -> mf contrast
    lead_in = 2.50
    pcm_all = decode_pcm_segment(MOVIE, start_s=lead_in, duration_s=expected_music)
    peak = max(abs(x) for x in pcm_all)
    dc = abs(sum(pcm_all) / len(pcm_all))
    rms_all = math.sqrt(sum(x * x for x in pcm_all) / len(pcm_all))
    clipped_ratio = sum(1 for x in pcm_all if abs(x) >= 0.999) / len(pcm_all)

    # Phrase 1 (mm. 1–6, f: beats 0..9) vs Phrase 2 echo (mm. 10–15, mf: beats 13.5..22.5)
    t_f0, t_f1 = PRESTO_TEMPO_MAP.span_seconds(0.0, 9.0)
    t_mf0, t_mf1 = PRESTO_TEMPO_MAP.span_seconds(13.5, 22.5)
    pcm_f = decode_pcm_segment(MOVIE, start_s=lead_in + t_f0 + 0.05, duration_s=(t_f1 - t_f0) - 0.1)
    pcm_mf = decode_pcm_segment(MOVIE, start_s=lead_in + t_mf0 + 0.05, duration_s=(t_mf1 - t_mf0) - 0.1)
    rms_f = math.sqrt(sum(x * x for x in pcm_f) / len(pcm_f))
    rms_mf = math.sqrt(sum(x * x for x in pcm_mf) / len(pcm_mf))
    dyn_ratio = rms_f / rms_mf if rms_mf > 0 else 0.0

    if peak > 1.0 or clipped_ratio > 0.002:
        raise SystemExit(
            f"Clipping detectado en audio MP4: peak={peak:.4f}, clipped_ratio={clipped_ratio:.5f}"
        )
    if dc > 0.005:
        raise SystemExit(f"DC offset excesivo en MP4: dc={dc:.5f}")
    if rms_all < 0.03:
        raise SystemExit(f"Nivel RMS demasiado bajo en MP4: rms={rms_all:.4f}")
    if dyn_ratio < 1.15:
        raise SystemExit(
            f"Contraste dinámico f/mf insuficiente en MP4: rms_f={rms_f:.4f}, rms_mf={rms_mf:.4f}, ratio={dyn_ratio:.2f}x"
        )

    print("MP4:", MOVIE)
    print(f"Duración: {result['duration_seconds']:.3f} s (esperada ~{expected_total:.3f} s, música={expected_music:.3f} s)")
    print(f"Resolución: {result['width']}x{result['height']}@{result['fps']}fps")
    print(f"Video: {result['video_codec']} | Audio: {result['audio_codec']}")
    print(f"Audio PCM: peak={peak:.4f} | rms={rms_all:.4f} | dc={dc:.6f} | clipped={clipped_ratio*100:.4f}%")
    print(f"Contraste terraza barroca f/mf: rms_f={rms_f:.4f} vs rms_mf={rms_mf:.4f} (ratio={dyn_ratio:.2f}x)")
    print("OK: piloto Presto 720p60 Scarlatti K. 141 aprobado (60 fps, clave limpio, sin clipping ni deriva).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
