from pathlib import Path

from groq import Groq, GroqError

from config import GROQ_API_KEY, MAX_UPLOAD_MB, WHISPER_MODEL
from schemas.speech import Segment, Transcript, Word


class TranscriptionError(Exception):
    """User-readable transcription failure."""


def transcribe(audio_path: Path, prompt: str | None = None) -> Transcript:
    audio_path = Path(audio_path)
    if not GROQ_API_KEY:
        raise TranscriptionError("GROQ_API_KEY is missing. Add it to your .env file.")
    size_mb = audio_path.stat().st_size / 1e6
    if size_mb > MAX_UPLOAD_MB:
        raise TranscriptionError(f"Audio is {size_mb:.1f} MB; limit is {MAX_UPLOAD_MB} MB.")

    kwargs = {}
    if prompt:
        kwargs["prompt"] = prompt

    client = Groq(api_key=GROQ_API_KEY)
    try:
        response = client.audio.transcriptions.create(
            file=(audio_path.name, audio_path.read_bytes()),
            model=WHISPER_MODEL,
            language="en",
            response_format="verbose_json",
            timestamp_granularities=["word", "segment"],
            temperature=0.0,  # reduces random variation
            **kwargs,
        )
    except GroqError as e:
        raise TranscriptionError(f"Groq request failed: {e}")

    data = response.model_dump()
    words = [Word(text=w["word"], start=w["start"], end=w["end"])
             for w in data.get("words") or []]
    segments = [Segment(id=f"seg_{i}", text=s["text"].strip(),
                        start=s["start"], end=s["end"])
                for i, s in enumerate(data.get("segments") or [])]

    warnings = []
    if not words:
        warnings.append("No word-level timestamps returned; pause analysis unavailable.")
    if not segments:
        raise TranscriptionError("No speech detected in the audio.")

    return Transcript(
        text=" ".join(s.text for s in segments),
        duration=data.get("duration") or segments[-1].end,
        segments=segments,
        words=words,
        warnings=warnings,
    )