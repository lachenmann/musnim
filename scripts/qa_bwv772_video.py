"""Technical QA for the J. S. Bach BWV 772 mm. 1-4 study video."""
from pathlib import Path

from musnim.video_qa import VideoQAError, assess_media, inspect_with_ffprobe

ROOT = Path(__file__).resolve().parents[1]
MOVIE = (
    ROOT / "media" / "videos" / "bwv772_study_demo"
    / "480p15" / "BachInvention1StudyDemo.mp4"
)


def main():
    try:
        result = assess_media(
            inspect_with_ffprobe(MOVIE),
            expected_duration=20.0,
            tolerance=1.0,
        )
    except VideoQAError as error:
        raise SystemExit(f"BWV 772 QA ERROR: {error}") from error
    print("MP4:", MOVIE)
    print("Duración:", result["duration_seconds"], "s")
    print("Resolución:", result["width"], "x", result["height"])
    print("Frecuencia:", result["fps"], "fps")
    print("Video:", result["video_codec"], "Audio:", result["audio_codec"])
    print("OK: estudio Bach BWV 772 cc. 1–4 con video, audio y duración próxima a 20 s.")


if __name__ == "__main__":
    main()
