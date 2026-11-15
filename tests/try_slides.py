import sys
from pathlib import Path

from config import TEMP_DIR
from pipeline.slides import process_pdf

deck = process_pdf(Path(sys.argv[1]), TEMP_DIR / "slides")
print(f"{deck.source_name}: {len(deck.slides)} slides | warnings: {deck.warnings}\n")
print(" #  words  font  area  imgs  flags")
for s in deck.slides:
    print(f"{s.slide_number:>2}  {s.word_count:>5}  {str(s.body_font_pt):>4}  "
          f"{s.text_area_ratio:>4}  {s.image_count:>4}  {s.flags}")
(TEMP_DIR / "slides.json").write_text(deck.model_dump_json(indent=2), encoding="utf-8")
print("\nSaved temp/slides.json and PNGs in temp/slides/")