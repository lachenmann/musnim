"""Technical QA for the Bach BWV 772 720p30 live-writing pilot with parallel views."""
from __future__ import annotations

from pathlib import Path
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from musnim.video_qa import VideoQAError, assess_media, inspect_with_ffprobe

ROOT = Path(__file__).resolve().parents[1]
MOVIE = (
    ROOT
    / "media"
    / "videos"
    / "bwv772_write_views_demo"
    / "720p30"
    / "BachInvention1WriteViewsDemo.mp4"
)


def main() -> None:
    try:
        result = assess_media(
            inspect_with_ffprobe(MOVIE),
            expected_duration=20.0,
            tolerance=4.0,
        )
    except VideoQAError as error:
        raise SystemExit(f"BWV 772 WRITE VIEWS 720p30 QA ERROR: {error}") from error

    if result["width"] < 1280 or result["height"] < 720:
        raise SystemExit(
            f"Resolución esperada >= 1280x720, obtenida {result['width']}x{result['height']}"
        )
    if result["fps"] < 29.5:
        raise SystemExit(f"FPS esperado 30.0, obtenido {result['fps']}")

    print("MP4:", MOVIE)
    print("Duración:", result["duration_seconds"], "s")
    print("Resolución:", f"{result['width']}x{result['height']}@{result['fps']}fps")
    print("Video:", result["video_codec"], "Audio:", result["audio_codec"])
    print("OK: piloto 720p30 Bach BWV 772 escritura en vivo aprobado.")


if __name__ == "__main__":
    main()
