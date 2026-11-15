import shutil
import subprocess
from pathlib import Path

from config import AUDIO_SAMPLE_RATE, SUPPORTED_VIDEO_EXTENSIONS


class MediaError(Exception):
    """Raised with a user-readable message when media processing fails."""


def check_ffmpeg() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise MediaError(f"{tool} not found on PATH. Install FFmpeg first.")


def get_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True,
    )
    try:
        return float(result.stdout.strip())
    except ValueError:
        raise MediaError(f"Could not read duration of {path.name}. Is it a valid media file?")


def extract_audio(video_path: Path, out_path: Path) -> Path:
    video_path = Path(video_path)
    if not video_path.exists():
        raise MediaError(f"File not found: {video_path}")
    if video_path.suffix.lower() not in SUPPORTED_VIDEO_EXTENSIONS:
        raise MediaError(f"Unsupported video type: {video_path.suffix}")
    check_ffmpeg()

    result = subprocess.run(
        ["ffmpeg", "-y", "-i", str(video_path),
         "-vn",                        # drop the video stream
         "-ac", "1",                   # mono
         "-ar", str(AUDIO_SAMPLE_RATE),
         "-c:a", "pcm_s16le",          # uncompressed 16-bit WAV
         str(out_path)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise MediaError(f"FFmpeg failed: {result.stderr[-300:]}")
    return Path(out_path)