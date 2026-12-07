"""Technical QA for the Bach BWV 772 parallel views video (PianoKeyboardView + PitchClassCircleView)."""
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
    / "bwv772_views_demo"
    / "480p15"
    / "BachInvention1ViewsDemo.mp4"
)


def main() -> None:
    try:
        result = assess_media(
            inspect_with_ffprobe(MOVIE),
            expected_duration=14.0,
            tolerance=4.0,
        )
    except VideoQAError as error:
        raise SystemExit(f"BWV 772 VIEWS QA ERROR: {error}") from error

    print("MP4:", MOVIE)
    print("Duración:", result["duration_seconds"], "s")
    print("Resolución:", f"{result['width']}x{result['height']}@{result['fps']}fps")
    print("Video:", result["video_codec"], "Audio:", result["audio_codec"])
    print("OK: cápsula de vistas paralelas BWV 772 aprobada.")


if __name__ == "__main__":
    main()
