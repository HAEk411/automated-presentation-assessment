import sys
from pathlib import Path

from config import TEMP_DIR
from pipeline.media import extract_audio, get_duration

video = Path(sys.argv[1])
wav = extract_audio(video, TEMP_DIR / "audio.wav")
print(f"Video duration: {get_duration(video):.1f}s")
print(f"Audio duration: {get_duration(wav):.1f}s")
print(f"Audio size: {wav.stat().st_size / 1e6:.1f} MB")