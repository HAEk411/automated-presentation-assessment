from pathlib import Path

import pymupdf

from config import (DENSE_WORD_THRESHOLD, MAX_SLIDES, REFERENCE_SLIDE_HEIGHT_PT,
                    RENDER_DPI, SMALL_FONT_PT)
from schemas.slides import SlideDeck, SlideInfo


class SlidesError(Exception):
    """User-readable slide processing failure."""


def _weighted_median(pairs: list[tuple[float, int]]) -> float | None:
    """Median font size where each size is weighted by how many characters use it."""
    if not pairs:
        return None
    pairs = sorted(pairs)
    total = sum(n for _, n in pairs)
    running = 0
    for size, n in pairs:
        running += n
        if running >= total / 2:
            return size


def process_pdf(pdf_path: Path, image_dir: Path) -> SlideDeck:
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise SlidesError(f"File not found: {pdf_path}")
    if pdf_path.suffix.lower() != ".pdf":
        raise SlidesError(f"Expected a .pdf file, got {pdf_path.suffix}")
    try:
        doc = pymupdf.open(pdf_path)
    except Exception as e:
        raise SlidesError(f"Could not open PDF: {e}")
    if doc.needs_pass:
        raise SlidesError("PDF is password-protected.")
    if doc.page_count == 0:
        raise SlidesError("PDF has no pages.")
    if doc.page_count > MAX_SLIDES:
        raise SlidesError(f"PDF has {doc.page_count} pages; limit is {MAX_SLIDES}.")

    image_dir.mkdir(parents=True, exist_ok=True)
    slides, warnings = [], []

    for number, page in enumerate(doc, start=1):
        if page.rect.height > page.rect.width and number == 1:
            warnings.append("Pages are portrait; this may not be a slide deck, "
                            "so font-size thresholds may be unreliable.")
        scale = REFERENCE_SLIDE_HEIGHT_PT / page.rect.height

        text = page.get_text("text", sort=True).strip()
        sizes, text_area = [], 0.0
        for block in page.get_text("dict")["blocks"]:
            if block["type"] != 0:  # 0 = text block; others are images
                continue
            x0, y0, x1, y1 = block["bbox"]
            text_area += (x1 - x0) * (y1 - y0)
            for line in block["lines"]:
                for span in line["spans"]:
                    n = len(span["text"].strip())
                    if n:
                        sizes.append((span["size"] * scale, n))

        word_count = len(text.split())
        body_font = _weighted_median(sizes)
        if body_font is not None:
            body_font = round(body_font, 1)

        flags = []
        if word_count == 0:
            flags.append("no_extractable_text")
        if word_count > DENSE_WORD_THRESHOLD:
            flags.append("dense_text")
        if body_font is not None and body_font < SMALL_FONT_PT:
            flags.append("small_text")

        image_path = image_dir / f"slide_{number:02d}.png"
        page.get_pixmap(dpi=RENDER_DPI).save(image_path)

        slides.append(SlideInfo(
            slide_number=number,
            text=text,
            word_count=word_count,
            body_font_pt=round(body_font, 1) if body_font else None,
            text_area_ratio=round(text_area / (page.rect.width * page.rect.height), 2),
            image_count=len(page.get_images()),
            flags=flags,
            image_path=str(image_path),
        ))

    if all(s.word_count == 0 for s in slides):
        warnings.append("No extractable text in any slide. The deck may be scanned or "
                        "image-only; text analysis is unavailable.")

    return SlideDeck(
        source_name=pdf_path.name,
        slides=slides,
        warnings=warnings,
        limitations=[
            "Thresholds (word count, font size) are screening heuristics, not design judgments.",
            "PDF text order can differ from visual reading order.",
            "Text inside images (charts, screenshots) is not extracted.",
            "Font sizes are normalized to a 16:9 reference slide.",
            "Tables and diagram labels count as text, so structured slides can be flagged as dense.",
        ],
    )