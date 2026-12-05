"""Technical QA for the M3.2 polyphonic multi-system score drawing video."""
from pathlib import Path

from musnim.video_qa import VideoQAError, assess_media, inspect_with_ffprobe

ROOT = Path(__file__).resolve().parents[1]
MOVIE = (
    ROOT / "media" / "videos" / "polyphonic_score_drawing_demo"
    / "480p15" / "PolyphonicScoreDrawingDemo.mp4"
)


def main():
    try:
        result = assess_media(
            inspect_with_ffprobe(MOVIE),
            expected_duration=22.0,
            tolerance=1.0,
        )
    except VideoQAError as error:
        raise SystemExit(f"POLYPHONIC QA ERROR: {error}") from error
    print("MP4:", MOVIE)
    print("Duración:", result["duration_seconds"], "s")
    print("Resolución:", result["width"], "x", result["height"])
    print("Frecuencia:", result["fps"], "fps")
    print("Video:", result["video_codec"], "Audio:", result["audio_codec"])
    print("OK: clip polifónico M3.2 con video, audio y duración próxima a 22 s.")


if __name__ == "__main__":
    main()
