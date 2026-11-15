import re

from schemas.assessment import (AssessmentResult, LLMAssessment, RejectedFinding,
                                VerifiedFinding)
from schemas.slides import SlideDeck
from schemas.speech import Transcript


def _norm(text: str) -> str:
    """Lowercase, drop punctuation, collapse spaces, so formatting differences don't matter."""
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def validate_findings(raw: LLMAssessment, transcript: Transcript,
                      deck: SlideDeck | None, provider_name: str) -> AssessmentResult:
    segments = {s.id: s for s in transcript.segments}
    slide_numbers = {s.slide_number for s in deck.slides} if deck else None

    verified, rejected = [], []
    for f in raw.findings:
        reasons = []
        start = end = None

        if f.kind != "insufficient_evidence":
            ev = f.evidence
            unknown = [sid for sid in ev.segment_ids if sid not in segments]
            if not ev.segment_ids:
                reasons.append("No segment IDs cited.")
            if unknown:
                reasons.append(f"Unknown segment IDs: {unknown}")
            if not ev.quote.strip():
                reasons.append("No evidence quote.")

            if ev.segment_ids and not unknown and ev.quote.strip():
                cited = [segments[sid] for sid in ev.segment_ids]
                cited_text = _norm(" ".join(s.text for s in cited))
                # "part one ... part two" quotes: every part must appear in the cited text
                parts = [_norm(p) for p in re.split(r"…|\.\.\.", ev.quote) if _norm(p)]
                if not parts or not all(p in cited_text for p in parts):
                    reasons.append("Quote not found in the cited segments.")
                start = min(s.start for s in cited)
                end = max(s.end for s in cited)

            if slide_numbers is not None:
                bad = [n for n in ev.slide_numbers if n not in slide_numbers]
                if bad:
                    reasons.append(f"Unknown slide numbers: {bad}")

            if f.kind == "improvement" and not f.recommendation.strip():
                reasons.append("Improvement finding has no recommendation.")

        if reasons:
            rejected.append(RejectedFinding(finding=f, reasons=reasons))
        else:
            verified.append(VerifiedFinding(**f.model_dump(), start=start, end=end))

    return AssessmentResult(
        provider=provider_name,
        findings=verified,
        rejected=rejected,
        limitations=[
            "Findings are verified only for evidence existence (IDs, quotes, slides), not for correctness of the judgment.",
            "Quotes are matched after normalizing case and punctuation.",
            "Timestamps come from the cited transcript segments.",
        ],
    )