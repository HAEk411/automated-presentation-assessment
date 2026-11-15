"""Image-only slides: read with OCR when installed, clear guidance when not."""
import shutil
import sys
import tempfile
from pathlib import Path

import pymupdf

import pipeline.slides_loader as slides_loader
from pipeline.ocr import ocr_available
from pipeline.slides_loader import load_slides

work = Path(tempfile.mkdtemp(prefix="ocr_"))

# A 3-slide deck: slide 1 has real text, slide 2 is a picture of text, slide 3 is a blank picture.
source = pymupdf.open()
page = source.new_page(width=960, height=540)
page.insert_text((60, 120), "Quarterly revenue growth", fontsize=40)
page.insert_text((60, 200), "New enterprise customers", fontsize=28)
image_of_text = source[0].get_pixmap(dpi=100)

deck_pdf = work / "mixed.pdf"
doc = pymupdf.open()
page = doc.new_page(width=960, height=540)
page.insert_text((60, 120), "Selectable slide title", fontsize=40)
page = doc.new_page(width=960, height=540)
page.insert_image(page.rect, pixmap=image_of_text)         # text exists only as pixels
doc.new_page(width=960, height=540)                         # nothing at all
doc.save(deck_pdf)

# --- without OCR: the problem is reported with the fix --------------------------------------------------
original = slides_loader.ocr_available
slides_loader.ocr_available = lambda: False
deck = load_slides(deck_pdf, work / "no_ocr")
slides_loader.ocr_available = original
assert deck.slides[0].word_count == 3
assert "no_extractable_text" in deck.slides[1].flags and "no_extractable_text" in deck.slides[2].flags
assert any("uv add rapidocr onnxruntime" in w and "2 of 3" in w for w in deck.warnings), deck.warnings

# --- with OCR ----------------------------------------------------------------------------------------------
if not ocr_available():
    print("All checks passed (OCR part skipped: rapidocr/onnxruntime not installed)")
    shutil.rmtree(work, ignore_errors=True)
    sys.exit(0)

steps = []
deck = load_slides(deck_pdf, work / "ocr", lambda done, total: steps.append((done, total)))
s1, s2, s3 = deck.slides
assert s1.flags == [] or "ocr_text" not in s1.flags, "selectable slides must not be OCR'd"
assert "ocr_text" in s2.flags and "no_extractable_text" not in s2.flags, s2.flags
text = s2.text.lower()
assert "quarterly" in text and "revenue" in text and "enterprise" in text, s2.text
assert s2.word_count >= 5 and 0 < s2.text_area_ratio < 1
assert s2.text.index("Quarterly") < s2.text.index("enterprise") or "quarterly" in text.splitlines()[0].lower()
assert s3.flags == ["no_extractable_text"], s3.flags          # a blank picture stays "no text"
assert steps[0] == (0, 2) and steps[-1] == (2, 2), steps       # progress covers only the 2 image slides
assert any("OCR" in w for w in deck.warnings)
assert any("OCR-read" in l for l in deck.limitations)
print("OCR text:", s2.text.replace("\n", " | "))
shutil.rmtree(work, ignore_errors=True)
print("All checks passed")
