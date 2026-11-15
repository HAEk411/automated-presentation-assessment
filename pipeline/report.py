"""Merges every stage's output into one Report. No model calls happen here."""
from datetime import datetime, timezone

from config import PAUSE_THRESHOLD_SECONDS
from schemas.alignment import AlignmentResult
from schemas.assessment import AssessmentResult, VerifiedFinding
from schemas.report import DeliveryNote, Report, ReportFinding
from schemas.slides import SlideDeck
from schemas.speech import SpeechMetrics, Transcript

WPM_REFERENCE_RANGE = (120, 170)   # heuristic comfort range, not a validated standard
PACE_VARIATION_RATIO = 1.3         # fastest / slowest 30 s window
WHOLE_TALK_CRITERIA = {"structure", "coherence"}
CONFIDENCE_RANK = {"high": 3, "medium": 2, "low": 1}
TOP_N = 3


def fmt_time(seconds: float | None) -> str:
    if seconds is None:
        return "n/a"
    minutes, secs = divmod(int(seconds), 60)
    return f"{minutes:02d}:{secs:02d}"


def calibrate(finding: VerifiedFinding) -> ReportFinding:
    """Lower confidence the evidence does not justify. Confidence is never raised."""
    confidence, note = finding.confidence, ""
    if finding.kind != "insufficient_evidence":
        segments = len(set(finding.evidence.segment_ids))
        if finding.criterion in WHOLE_TALK_CRITERIA and segments < 2 and confidence != "low":
            confidence = "low"
            note = "Lowered to low: this criterion concerns the whole talk but cites a single segment."
        elif confidence == "high" and segments < 2:
            confidence = "medium"
            note = "Lowered to medium: 'high' needs two or more supporting segments."
    return ReportFinding(**{**finding.model_dump(), "confidence": confidence,
                            "confidence_note": note})


def build_delivery_notes(m: SpeechMetrics) -> list[DeliveryNote]:
    low, high = WPM_REFERENCE_RANGE
    if m.wpm < low:
        position = f"below the {low}-{high} WPM reference range"
    elif m.wpm > high:
        position = f"above the {low}-{high} WPM reference range"
    else:
        position = f"within the {low}-{high} WPM reference range"
    notes = [DeliveryNote(
        label="Speaking rate", value=f"{m.wpm:.0f} words/min",
        note=f"{position} (a heuristic range, not a standard). "
             "Calculated as words divided by minutes, from the first to the last spoken word.")]

    rates = [w.wpm for w in m.window_wpm]
    if len(rates) >= 2 and min(rates) > 0 and max(rates) / min(rates) >= PACE_VARIATION_RATIO:
        notes.append(DeliveryNote(
            label="Pace variation", value=f"{min(rates):.0f} to {max(rates):.0f} words/min",
            note="Pace changes noticeably between 30-second windows."))

    if m.fillers:
        listing = ", ".join(sorted({f.text for f in m.fillers}))
        notes.append(DeliveryNote(
            label="Filler words", value=f"{len(m.fillers)} ({m.fillers_per_minute}/min)",
            note=f"Found: {listing}. Counted from the transcript."))
    else:
        notes.append(DeliveryNote(
            label="Filler words", value="0 detected",
            note="Speech recognition often omits 'um' and 'uh', so this may be an undercount."))
    if m.ambiguous_counts:
        listing = ", ".join(f"{w} x{n}" for w, n in sorted(m.ambiguous_counts.items()))
        notes.append(DeliveryNote(
            label="Words that can be fillers", value=listing,
            note="Listed but not counted, because they are often normal words."))

    notes.append(DeliveryNote(
        label=f"Pauses of {PAUSE_THRESHOLD_SECONDS}s or longer", value=str(len(m.pauses)),
        note=(f"Longest {m.longest_pause_seconds:.1f}s; {m.mid_phrase_pause_count} occurred "
              "mid-phrase (possible hesitation), the rest after punctuation (natural rhythm). "
              "Based on word timestamps, so approximate.")))
    return notes


def _slide_flag_summary(deck: SlideDeck) -> dict[str, list[int]]:
    summary: dict[str, list[int]] = {}
    for slide in deck.slides:
        for flag in slide.flags:
            summary.setdefault(flag, []).append(slide.slide_number)
    return summary


def _rank(finding: ReportFinding):
    return (-CONFIDENCE_RANK[finding.confidence], finding.start if finding.start is not None else 1e9)


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def build_report(*, source_video: str, source_slides: str, transcript: Transcript,
                 deck: SlideDeck, metrics: SpeechMetrics | None,
                 alignment: AlignmentResult | None, assessment: AssessmentResult | None,
                 warnings: list[str], timings: dict[str, float]) -> Report:
    calibrated = [calibrate(f) for f in assessment.findings] if assessment else []
    findings = [f for f in calibrated if f.kind != "insufficient_evidence"]
    not_assessed = [f for f in calibrated if f.kind == "insufficient_evidence"]
    strengths = sorted((f for f in findings if f.kind == "strength"), key=_rank)[:TOP_N]
    priorities = sorted((f for f in findings if f.kind == "improvement"), key=_rank)[:TOP_N]

    limitations = [
        "Speech recognition can mishear words, which affects transcript-based findings and filler counts.",
        "Content findings come from a language model. Code verifies that their quotes, "
        "segments and slides exist, not that the judgment is correct.",
        "Non-verbal communication (gestures, eye contact, posture) is not assessed.",
        "No overall score is given: the criteria have not been validated against human reviewers.",
    ]
    for source in (assessment, metrics, deck, alignment):
        if source is not None:
            limitations += source.limitations

    return Report(
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        source_video=source_video, source_slides=source_slides,
        provider=assessment.provider if assessment else None,
        duration_seconds=transcript.duration, transcript=transcript, metrics=metrics,
        delivery_notes=build_delivery_notes(metrics) if metrics else [],
        deck=deck, slide_flag_summary=_slide_flag_summary(deck), alignment=alignment,
        findings=findings, not_assessed=not_assessed,
        rejected_count=len(assessment.rejected) if assessment else 0,
        strengths=strengths, priorities=priorities, timings=timings,
        warnings=_unique(warnings), limitations=_unique(limitations))
