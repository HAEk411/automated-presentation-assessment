from pydantic import BaseModel

from schemas.alignment import AlignmentResult
from schemas.assessment import VerifiedFinding
from schemas.slides import SlideDeck
from schemas.speech import SpeechMetrics, Transcript


class ReportFinding(VerifiedFinding):
    """A verified finding after confidence calibration."""
    confidence_note: str = ""


class DeliveryNote(BaseModel):
    label: str
    value: str
    note: str = ""


class Report(BaseModel):
    schema_version: int = 1
    created_at: str
    source_video: str
    source_slides: str
    provider: str | None            # None = assessment was skipped or failed
    duration_seconds: float
    transcript: Transcript
    metrics: SpeechMetrics | None
    delivery_notes: list[DeliveryNote]
    deck: SlideDeck
    slide_flag_summary: dict[str, list[int]]
    alignment: AlignmentResult | None
    findings: list[ReportFinding]       # strengths and improvements
    not_assessed: list[ReportFinding]   # criteria with insufficient evidence
    rejected_count: int                 # model findings dropped by the evidence validator
    strengths: list[ReportFinding]      # top picks
    priorities: list[ReportFinding]     # top improvements, most reliable first
    timings: dict[str, float] = {}
    warnings: list[str] = []
    limitations: list[str] = []
