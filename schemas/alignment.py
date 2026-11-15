from pydantic import BaseModel


class SegmentAlignment(BaseModel):
    segment_id: str
    slide_number: int | None  # None = no slide matched well enough
    overlap_score: float      # share of the segment's content words found on the best slide
    sequence_ratio: float     # share of the segment's key words found on that slide in the same order
    reads_slide: bool         # True = the segment closely follows the slide's wording


class AlignmentResult(BaseModel):
    experimental: bool = True
    segments: list[SegmentAlignment]
    reading_ratio: float | None        # share of spoken words in segments that follow slide text
    matched_segment_ratio: float       # share of segments matched to a slide
    unmatched_slides: list[int]        # slides (with text) that no segment matched
    order_consistency: float | None    # share of consecutive matches that move forward in the deck
    limitations: list[str]
