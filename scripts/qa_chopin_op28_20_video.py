"""Technical QA for the F. Chopin Prelude Op. 28 No. 20 (mm. 1-5) study video."""
from pathlib import Path

from musnim.video_qa import VideoQAError, assess_media, inspect_with_ffprobe

ROOT = Path(__file__).resolve().parents[1]
MOVIE = (
    ROOT / "media" / "videos" / "chopin_op28_20_study_demo"
    / "480p15" / "ChopinPrelude20StudyDemo.mp4"
)


def main():
    try:
        result = assess_media(
            inspect_with_ffprobe(MOVIE),
            expected_duration=24.0,
            tolerance=1.0,
        )
    except VideoQAError as error:
        raise SystemExit(f"CHOPIN OP.28 NO.20 QA ERROR: {error}") from error
    print("MP4:", MOVIE)
    print("Duración:", result["duration_seconds"], "s")
    print("Resolución:", result["width"], "x", result["height"])
    print("Frecuencia:", result["fps"], "fps")
    print("Video:", result["video_codec"], "Audio:", result["audio_codec"])
    print("OK: estudio Chopin op. 28 nº 20 (cc. 1–5) con video, audio y duración próxima a 24 s.")


if __name__ == "__main__":
    main()
