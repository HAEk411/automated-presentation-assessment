from pydantic import BaseModel


class SlideInfo(BaseModel):
    slide_number: int
    text: str
    word_count: int
    body_font_pt: float | None  # char-weighted median, normalized to a 540pt-high slide
    text_area_ratio: float      # share of the page covered by text blocks
    image_count: int
    flags: list[str]            # "dense_text", "small_text", "no_extractable_text"
    image_path: str | None


class SlideDeck(BaseModel):
    source_name: str
    slides: list[SlideInfo]
    warnings: list[str] = []
    limitations: list[str]