import pymupdf

from config import TEMP_DIR
from pipeline.slides import process_pdf

pdf = TEMP_DIR / "synthetic.pdf"
doc = pymupdf.open()
p1 = doc.new_page(width=960, height=540)
p1.insert_text((50, 100), "Quarterly results overview", fontsize=40)
p2 = doc.new_page(width=960, height=540)
p2.insert_textbox(pymupdf.Rect(30, 30, 930, 500), " ".join(["word"] * 120), fontsize=10)
doc.new_page(width=960, height=540)  # blank
doc.save(pdf)

deck = process_pdf(pdf, TEMP_DIR / "synthetic_slides")
s1, s2, s3 = deck.slides

assert s1.word_count == 3 and s1.flags == [], s1
assert abs(s1.body_font_pt - 40) < 1, s1.body_font_pt
assert s2.word_count == 120 and set(s2.flags) == {"dense_text", "small_text"}, s2.flags
assert s3.flags == ["no_extractable_text"], s3.flags
assert all(__import__("os").path.exists(s.image_path) for s in deck.slides)
print("All checks passed")