"""Single entry point for slide files: PDF directly, PPTX via LibreOffice or text-only fallback."""
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from config import DENSE_WORD_THRESHOLD, MAX_SLIDES
from pipeline.ocr import INSTALL_HINT, SlideOCR, ocr_available
from pipeline.slides import SlidesError, process_pdf
from schemas.slides import SlideDeck, SlideInfo

SUPPORTED_SLIDE_EXTENSIONS = {".pdf", ".pptx"}
LIBREOFFICE_TIMEOUT_SECONDS = 120


def load_slides(path: Path, work_dir: Path,
                ocr_progress: Callable[[int, int], None] | None = None) -> SlideDeck:
    path = Path(path)
    if not path.exists():
        raise SlidesError(f"File not found: {path}")
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        deck = process_pdf(path, Path(work_dir) / "slides")
    elif suffix == ".pptx":
        deck = process_pptx(path, Path(work_dir))
    else:
        raise SlidesError(f"Unsupported slide format: {suffix}. Use PDF or PPTX.")
    return _read_image_slides_with_ocr(deck, ocr_progress)


def _read_image_slides_with_ocr(deck: SlideDeck,
                                progress: Callable[[int, int], None] | None) -> SlideDeck:
    """Slides without selectable text (often image-only PDFs) are read with OCR when available."""
    targets = [s for s in deck.slides if "no_extractable_text" in s.flags and s.image_path]
    if not targets:
        return deck
    if not ocr_available():
        deck.warnings.append(
            f"{len(targets)} of {len(deck.slides)} slides have no selectable text, so they may be "
            f"images. To read them, install OCR support: {INSTALL_HINT}")
        return deck

    reader, recovered = SlideOCR(), 0
    for done, slide in enumerate(targets):
        if progress:
            progress(done, len(targets))
        reading = reader.read(slide.image_path)
        if not reading.text.strip():
            continue
        words = len(reading.text.split())
        slide.flags = [f for f in slide.flags if f != "no_extractable_text"] + ["ocr_text"]
        if words > DENSE_WORD_THRESHOLD:
            slide.flags.append("dense_text")
        slide.text, slide.word_count, slide.text_area_ratio = reading.text, words, reading.text_area_ratio
        recovered += 1
    if progress:
        progress(len(targets), len(targets))

    if recovered:
        deck.warnings = [w for w in deck.warnings if not w.startswith("No extractable text in any slide")]
        deck.warnings.append(f"Text on {recovered} slide(s) without selectable text was read with OCR. "
                             "It may contain errors, and font sizes are not measured for those slides.")
        deck.limitations.append("OCR-read slides: the text may contain errors, and font-size checks "
                                "are unavailable for them.")
    return deck


def _convert_with_libreoffice(pptx_path: Path, work_dir: Path) -> tuple[Path | None, str]:
    """Returns (pdf_path, reason). pdf_path is None when conversion is not possible."""
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if exe is None:
        return None, "LibreOffice was not found"
    try:
        result = subprocess.run(
            [exe, "--headless", "--convert-to", "pdf", "--outdir", str(work_dir), str(pptx_path)],
            capture_output=True, text=True, timeout=LIBREOFFICE_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        return None, "LibreOffice timed out"
    pdf = work_dir / (pptx_path.stem + ".pdf")
    if result.returncode != 0 or not pdf.exists():
        return None, "LibreOffice could not convert the file"
    return pdf, ""


def process_pptx(pptx_path: Path, work_dir: Path) -> SlideDeck:
    pdf, reason = _convert_with_libreoffice(pptx_path, work_dir)
    if pdf is not None:
        deck = process_pdf(pdf, work_dir / "slides")
        deck.source_name = pptx_path.name
        deck.warnings.append("PPTX was rendered to PDF with LibreOffice; "
                             "fonts and layout may differ slightly from PowerPoint.")
        return deck
    deck = _pptx_text_only(pptx_path)
    deck.warnings.append(f"{reason}, so the PPTX was analyzed as text only "
                         "(no slide images, font sizes or layout checks).")
    return deck


def _pptx_text_only(pptx_path: Path) -> SlideDeck:
    try:
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE_TYPE
    except ImportError:
        raise SlidesError("python-pptx is not installed. Run: uv add python-pptx")
    try:
        presentation = Presentation(str(pptx_path))
    except Exception as e:
        raise SlidesError(f"Could not open PPTX: {e}")

    if len(presentation.slides) == 0:
        raise SlidesError("The PPTX has no slides.")
    if len(presentation.slides) > MAX_SLIDES:
        raise SlidesError(f"The PPTX has {len(presentation.slides)} slides; limit is {MAX_SLIDES}.")

    slides = []
    for number, slide in enumerate(presentation.slides, start=1):
        parts, pictures = [], 0
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text_frame.text.strip():
                parts.append(shape.text_frame.text.strip())
            if getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    for cell in row.cells:
                        if cell.text.strip():
                            parts.append(cell.text.strip())
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                pictures += 1
        text = "\n".join(parts)
        word_count = len(text.split())
        flags = []
        if word_count == 0:
            flags.append("no_extractable_text")
        if word_count > DENSE_WORD_THRESHOLD:
            flags.append("dense_text")
        slides.append(SlideInfo(slide_number=number, text=text, word_count=word_count,
                                body_font_pt=None, text_area_ratio=0.0, image_count=pictures,
                                flags=flags, image_path=None))

    return SlideDeck(
        source_name=pptx_path.name,
        slides=slides,
        limitations=[
            "Text-only PPTX analysis: no rendering, font sizes or layout checks.",
            "Text inside grouped shapes, charts and images is not extracted.",
            "Thresholds (word count) are screening heuristics, not design judgments.",
        ],
    )
