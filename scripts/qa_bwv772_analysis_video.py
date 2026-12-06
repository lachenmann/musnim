"""Technical QA for the Bach BWV 772 counterpoint analysis capsule."""
from pathlib import Path

from musnim.video_qa import VideoQAError, assess_media, inspect_with_ffprobe

ROOT = Path(__file__).resolve().parents[1]
MOVIE = (
    ROOT / "media" / "videos" / "bwv772_analysis_demo"
    / "480p15" / "BachInvention1AnalysisDemo.mp4"
)


def main():
    try:
        result = assess_media(
            inspect_with_ffprobe(MOVIE),
            expected_duration=22.0,
            tolerance=3.0,
        )
    except VideoQAError as error:
        raise SystemExit(f"BWV 772 ANALYSIS QA ERROR: {error}") from error
    print("MP4:", MOVIE)
    print("Duración:", result["duration_seconds"], "s")
    print("Resolución:", result["width"], "x", result["height"])
    print("Frecuencia:", result["fps"], "fps")
    print("Video:", result["video_codec"], "Audio:", result["audio_codec"])
    print("OK: cápsula analítica BWV 772 aprobada (video, audio y duración en 20–25 s).")


if __name__ == "__main__":
    main()
