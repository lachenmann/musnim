"""Technical + dynamic-arc QA for the Zarathustra Particell 720p30 analytical pilot."""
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
sys.path.insert(0, str(ROOT / "projects" / "ZAR-001" / "scenes"))

from zarathustra_particell_demo import ZARATHUSTRA_TEMPO_MAP  # noqa: E402
from musnim.video_qa import VideoQAError, assess_media, inspect_with_ffprobe  # noqa: E402

MOVIE = (
    ROOT
    / "media"
    / "videos"
    / "zarathustra_particell_demo"
    / "720p30"
    / "ZarathustraParticellDemo.mp4"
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
    music_s = ZARATHUSTRA_TEMPO_MAP.beat_to_seconds(84.0)
    # 0.95 title + 0.85 wait + 0.55 fade + 1.35 frame + music + 0.20 playhead + 1.30 pullback + 1.00 hold
    lead_in = 3.70
    expected_total = lead_in + music_s + 2.50

    try:
        result = assess_media(
            inspect_with_ffprobe(MOVIE),
            expected_duration=expected_total,
            tolerance=4.0,
        )
    except VideoQAError as error:
        raise SystemExit(f"ZARATHUSTRA PARTICELL QA ERROR: {error}") from error

    if result["width"] < 1280 or result["height"] < 720:
        raise SystemExit(
            f"Resolución esperada >= 1280x720, obtenida {result['width']}x{result['height']}"
        )
    if result["fps"] < 29.5:
        raise SystemExit(f"FPS esperado 30.0, obtenido {result['fps']}")

    # Inspect PCM level, zero clipping, and genuine dynamic arc (pp opening mm. 1-4 vs ff/fff climax mm. 19-21)
    pcm_all = decode_pcm_segment(MOVIE, start_s=lead_in, duration_s=music_s)
    peak = max(abs(x) for x in pcm_all)
    dc = abs(sum(pcm_all) / len(pcm_all))
    clipped_ratio = sum(1 for x in pcm_all if abs(x) >= 0.999) / len(pcm_all)

    t_pp0, t_pp1 = ZARATHUSTRA_TEMPO_MAP.span_seconds(0.0, 14.0)
    t_ff0, t_ff1 = ZARATHUSTRA_TEMPO_MAP.span_seconds(72.0, 82.0)
    pcm_pp = decode_pcm_segment(MOVIE, start_s=lead_in + t_pp0 + 0.2, duration_s=(t_pp1 - t_pp0) - 0.4)
    pcm_ff = decode_pcm_segment(MOVIE, start_s=lead_in + t_ff0 + 0.1, duration_s=(t_ff1 - t_ff0) - 0.2)
    rms_pp = math.sqrt(sum(x * x for x in pcm_pp) / len(pcm_pp))
    rms_ff = math.sqrt(sum(x * x for x in pcm_ff) / len(pcm_ff))
    arc_ratio = rms_ff / rms_pp if rms_pp > 0 else 0.0

    # Broadening ratio: m. 21 vs m. 1
    m1_dur = ZARATHUSTRA_TEMPO_MAP.beat_to_seconds(4.0)
    m21_start, m21_end = ZARATHUSTRA_TEMPO_MAP.span_seconds(80.0, 84.0)
    m21_dur = m21_end - m21_start
    broaden_ratio = m21_dur / m1_dur

    if peak > 1.0 or clipped_ratio > 0.002:
        raise SystemExit(
            f"Clipping detectado en MP4: peak={peak:.4f}, clipped_ratio={clipped_ratio:.5f}"
        )
    if dc > 0.005:
        raise SystemExit(f"DC offset excesivo en MP4: dc={dc:.5f}")
    if arc_ratio < 2.0:
        raise SystemExit(
            f"Arco dinámico pp -> fff insuficiente: rms_pp={rms_pp:.4f}, rms_ff={rms_ff:.4f}, ratio={arc_ratio:.2f}x"
        )

    print("MP4:", MOVIE)
    print(f"Duración: {result['duration_seconds']:.3f} s (esperada ~{expected_total:.3f} s, música={music_s:.3f} s)")
    print(f"Resolución: {result['width']}x{result['height']}@{result['fps']}fps")
    print(f"Video: {result['video_codec']} | Audio: {result['audio_codec']}")
    print(f"Audio PCM: peak={peak:.4f} | dc={dc:.6f} | clipped={clipped_ratio*100:.4f}%")
    print(f"Arco dinámico (pp cc.1-4 vs ff/fff cc.19-21): rms_pp={rms_pp:.4f} -> rms_ff={rms_ff:.4f} (ratio={arc_ratio:.2f}x)")
    print(f"Ensanchamiento cadencial (c.1={m1_dur:.2f}s vs c.21={m21_dur:.2f}s, ratio={broaden_ratio:.2f}x)")
    print("OK: piloto analítico 720p30 Zarathustra Particell aprobado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
