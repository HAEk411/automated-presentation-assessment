from typing import Protocol

from pipeline.evidence import validate_findings
from schemas.assessment import AssessmentResult, Evidence, Finding, LLMAssessment
from schemas.slides import SlideDeck
from schemas.speech import Transcript

class AssessmentError(Exception):
    """User-readable assessment failure."""

class AssessmentProvider(Protocol):
    name: str

    def assess(self, transcript: Transcript, deck: SlideDeck | None) -> LLMAssessment: ...


class MockProvider:
    """Offline stand-in. Its output is fake on purpose and labelled [MOCK]."""
    name = "mock"

    def assess(self, transcript: Transcript, deck: SlideDeck | None) -> LLMAssessment:
        first, last = transcript.segments[0], transcript.segments[-1]
        return LLMAssessment(findings=[
            Finding(criterion="opening", kind="strength",
                    observation="[MOCK] The talk starts with its subject.",
                    evidence=Evidence(quote=first.text, segment_ids=[first.id]),
                    confidence="low"),
            Finding(criterion="conclusion", kind="improvement",
                    observation="[MOCK] The final segment may not summarize the talk.",
                    evidence=Evidence(quote=last.text, segment_ids=[last.id]),
                    recommendation="[MOCK] End with a one-sentence summary.",
                    confidence="low"),
            Finding(criterion="examples_evidence", kind="insufficient_evidence",
                    observation="[MOCK] The mock provider does not judge examples.",
                    confidence="low"),
        ])


def run_assessment(transcript: Transcript, deck: SlideDeck | None,
                   provider: AssessmentProvider) -> AssessmentResult:
    raw = provider.assess(transcript, deck)
    return validate_findings(raw, transcript, deck, provider.name)