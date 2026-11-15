from pydantic import BaseModel


class Word(BaseModel):
    text: str
    start: float
    end: float


class Segment(BaseModel):
    id: str  # e.g. "seg_0", cited later as evidence
    text: str
    start: float
    end: float


class Transcript(BaseModel):
    text: str
    duration: float
    segments: list[Segment]
    words: list[Word]
    warnings: list[str] = []


class FillerInstance(BaseModel):
    text: str
    start: float
    segment_id: str


class Pause(BaseModel):
    start: float
    end: float
    duration: float
    after_punctuation: bool  # True = natural boundary, False = mid-phrase hesitation
    segment_id: str


class WindowRate(BaseModel):
    start: float
    end: float
    wpm: float


class SpeechMetrics(BaseModel):
    word_count: int
    speaking_seconds: float
    wpm: float
    window_wpm: list[WindowRate]
    fillers: list[FillerInstance]
    fillers_per_minute: float
    ambiguous_counts: dict[str, int]
    pauses: list[Pause]
    total_pause_seconds: float
    longest_pause_seconds: float
    mid_phrase_pause_count: int
    limitations: list[str]