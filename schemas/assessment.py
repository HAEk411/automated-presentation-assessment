from typing import Literal

from pydantic import BaseModel

Criterion = Literal["opening", "structure", "coherence",
                    "explanation", "examples_evidence", "conclusion"]


class Evidence(BaseModel):
    quote: str = ""
    segment_ids: list[str] = []
    slide_numbers: list[int] = []


class Finding(BaseModel):
    """What the LLM (or mock) returns. Nothing here is trusted yet."""
    criterion: Criterion
    kind: Literal["strength", "improvement", "insufficient_evidence"]
    observation: str
    evidence: Evidence = Evidence()
    recommendation: str = ""
    confidence: Literal["low", "medium", "high"]


class LLMAssessment(BaseModel):
    findings: list[Finding]


class VerifiedFinding(Finding):
    """A finding that passed validation, with timestamps computed by code."""
    start: float | None = None
    end: float | None = None


class RejectedFinding(BaseModel):
    finding: Finding
    reasons: list[str]


class AssessmentResult(BaseModel):
    provider: str
    findings: list[VerifiedFinding]
    rejected: list[RejectedFinding]
    limitations: list[str]