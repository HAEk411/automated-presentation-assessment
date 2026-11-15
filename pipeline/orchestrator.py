"""Runs the whole pipeline. The UI calls this and nothing else.

Order matters: slides are processed first (local and cheap), so a bad slide file fails
before any audio is sent to an external service.
"""
import time
from pathlib import Path
from typing import Callable

from config import SUPPORTED_VIDEO_EXTENSIONS
from pipeline.alignment import compute_alignment
from pipeline.assessment import AssessmentError, AssessmentProvider, run_assessment
from pipeline.media import MediaError, extract_audio, get_duration
from pipeline.report import build_report
from pipeline.slides import SlidesError
from pipeline.slides_loader import load_slides
from pipeline.speech_metrics import SpeechMetricsError, compute_speech_metrics
from pipeline.transcription import TranscriptionError, transcribe
from schemas.report import Report
from schemas.slides import SlideDeck
from schemas.speech import Transcript

MAX_DURATION_SECONDS = 600  # keeps the extracted audio under Groq's 25 MB free-tier upload limit

Progress = Callable[[str, float, str], None]

# Free-tier language-model limits are per minute, so the slide text sent in the prompt is capped.
PROMPT_SLIDE_CHAR_BUDGET = 6000   # total slide characters sent to the model
PROMPT_SLIDE_CHARS_MAX = 400      # per slide
MIN_SEGMENTS_FOR_MISMATCH_CHECK = 3
MISMATCH_MATCH_RATIO = 0.2        # below this share of matched segments, warn about the slide pair


def friendly_groq_error(message: str) -> str:
    """Turns a raw rate-limit or size error into advice; other messages pass through."""
    low = message.lower()
    if any(k in low for k in ("rate limit", "429", "413", "too large", "tokens per minute", "quota")):
        return ("The free-tier limit of the Groq service was reached, or the request was too large. "
                "Wait a minute and try again, or analyze a shorter talk. "
                f"Details: {message[:200]}")
    return message


def deck_for_prompt(deck: SlideDeck) -> SlideDeck:
    """A copy of the deck whose slide text fits the prompt budget (the report keeps the full text)."""
    per_slide = max(60, min(PROMPT_SLIDE_CHARS_MAX, PROMPT_SLIDE_CHAR_BUDGET // max(len(deck.slides), 1)))
    slides = [s.model_copy(update={"text": " ".join(s.text.split())[:per_slide]}) for s in deck.slides]
    return deck.model_copy(update={"slides": slides})


class PipelineError(Exception):
    """A stage failed in a way the user can understand. `stage` says which one."""

    def __init__(self, stage: str, message: str):
        super().__init__(f"{stage}: {message}")
        self.stage = stage
        self.message = message


def run_analysis(transcript: Transcript, deck: SlideDeck,
                 provider: AssessmentProvider | None, *, source_video: str,
                 source_slides: str, timings: dict[str, float] | None = None,
                 progress: Progress | None = None) -> Report:
    """Everything after ingestion. Works on in-memory data, so it can run without any file or API."""
    progress = progress or (lambda *_: None)
    timings = dict(timings or {})
    warnings = list(transcript.warnings) + list(deck.warnings)

    progress("metrics", 0.60, "Calculating delivery metrics")
    started = time.perf_counter()
    try:
        metrics = compute_speech_metrics(transcript)
    except SpeechMetricsError as e:
        metrics = None
        warnings.append(f"Delivery metrics unavailable: {e}")
    timings["metrics"] = round(time.perf_counter() - started, 2)

    progress("alignment", 0.68, "Matching speech to slides (experimental)")
    started = time.perf_counter()
    alignment = compute_alignment(transcript, deck)
    timings["alignment"] = round(time.perf_counter() - started, 2)
    if (len(transcript.segments) >= MIN_SEGMENTS_FOR_MISMATCH_CHECK
            and any(s.word_count for s in deck.slides)
            and alignment.matched_segment_ratio < MISMATCH_MATCH_RATIO):
        warnings.append("The slides and the recording share very little wording. "
                        "Check that you uploaded the matching pair.")

    assessment = None
    if provider is None:
        warnings.append("Content assessment was skipped.")
    else:
        progress("assessment", 0.75, "Assessing content and explanation")
        started = time.perf_counter()
        try:
            assessment = run_assessment(transcript, deck_for_prompt(deck), provider)
        except Exception as e:  # a failing model must not discard the deterministic results
            label = str(e) if isinstance(e, AssessmentError) else f"{type(e).__name__}: {e}"
            warnings.append(f"Content assessment unavailable: {friendly_groq_error(label)}")
        timings["assessment"] = round(time.perf_counter() - started, 2)

    progress("report", 0.95, "Building the report")
    return build_report(source_video=source_video, source_slides=source_slides,
                        transcript=transcript, deck=deck, metrics=metrics,
                        alignment=alignment, assessment=assessment,
                        warnings=warnings, timings=timings)


def run_pipeline(video_path: Path, slides_path: Path, work_dir: Path,
                 provider: AssessmentProvider | None, progress: Progress | None = None,
                 transcribe_fn: Callable[[Path], Transcript] = transcribe,
                 video_label: str | None = None, slides_label: str | None = None) -> Report:
    progress = progress or (lambda *_: None)
    video_path, slides_path, work_dir = Path(video_path), Path(slides_path), Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    timings: dict[str, float] = {}

    progress("slides", 0.05, "Reading slides")
    started = time.perf_counter()
    def on_ocr(done: int, total: int) -> None:
        progress("slides", 0.05 + 0.10 * done / total, f"Reading slides with OCR ({done}/{total})")

    try:
        deck = load_slides(slides_path, work_dir, on_ocr)
    except SlidesError as e:
        raise PipelineError("Slides", str(e))
    timings["slides"] = round(time.perf_counter() - started, 2)

    progress("audio", 0.15, "Extracting audio")
    started = time.perf_counter()
    audio_path = work_dir / "audio.wav"
    if video_path.suffix.lower() not in SUPPORTED_VIDEO_EXTENSIONS:
        raise PipelineError("Video", f"Unsupported video type '{video_path.suffix}'. Use one of: "
                                     f"{', '.join(sorted(SUPPORTED_VIDEO_EXTENSIONS))}.")
    try:
        duration = get_duration(video_path)
        if duration > MAX_DURATION_SECONDS:
            raise PipelineError("Video", f"The video is {duration / 60:.1f} minutes long; "
                                         f"this POC accepts up to {MAX_DURATION_SECONDS // 60} minutes.")
        extract_audio(video_path, audio_path)
    except MediaError as e:
        raise PipelineError("Video", str(e))
    timings["audio"] = round(time.perf_counter() - started, 2)

    progress("transcription", 0.25, "Transcribing speech")
    started = time.perf_counter()
    try:
        transcript = transcribe_fn(audio_path)
    except TranscriptionError as e:
        raise PipelineError("Transcription", friendly_groq_error(str(e)))
    finally:
        audio_path.unlink(missing_ok=True)  # the audio is not needed after this point
    timings["transcription"] = round(time.perf_counter() - started, 2)

    return run_analysis(transcript, deck, provider, source_video=video_label or video_path.name,
                        source_slides=slides_label or slides_path.name, timings=timings,
                        progress=progress)
