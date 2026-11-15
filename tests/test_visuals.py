"""Every dashboard chart builds a valid Vega-Lite spec, and returns None when there is nothing to draw."""
import shutil
import tempfile
from pathlib import Path

import pipeline.visuals as vis
from pipeline.orchestrator import run_analysis
from schemas.slides import SlideDeck, SlideInfo
from schemas.speech import Segment, Transcript
from tests.sample_data import build_sample_report

work = Path(tempfile.mkdtemp(prefix="vis_"))
report, _ = build_sample_report(work)

# --- a full report: all charts exist and their specs validate ---------------------------------------------
charts = {
    "bullet": vis.pace_bullet(report.metrics.wpm), "pace": vis.pace_over_time(report),
    "events": vis.events_timeline(report), "hist": vis.pause_histogram(report),
    "fillers": vis.fillers_by_word(report), "findings": vis.findings_by_criterion(report),
    "donut": vis.slide_health_donut(report), "words": vis.words_per_slide(report),
    "fonts": vis.font_per_slide(report), "gantt": vis.slide_timeline(report)}
for name, chart in charts.items():
    assert chart is not None, name
    spec = chart.to_dict()                       # raises if the spec is not valid Vega-Lite
    assert spec, name

# --- chart data matches the report ------------------------------------------------------------------------------
donut = charts["donut"].to_dict()
counts = {row["Category"]: row["Slides"] for row in donut["datasets"][next(iter(donut["datasets"]))]} \
    if "datasets" in donut else {}
assert sum(counts.values()) == len(report.deck.slides), counts
assert counts.get("Dense text") == 1 and counts.get("Small text") == 1, counts   # slide 3 dense, slide 4 small
bullet = charts["bullet"].to_dict()
assert "layer" in bullet and len(bullet["layer"]) == 3

# --- nothing to draw -> None, never an empty chart --------------------------------------------------------------
empty_deck = SlideDeck(source_name="d.pdf", limitations=[], slides=[SlideInfo(
    slide_number=1, text="", word_count=0, body_font_pt=None, text_area_ratio=0, image_count=0,
    flags=["ocr_text"], image_path=None)])
tiny = Transcript(text="x", duration=1, words=[], segments=[Segment(id="seg_0", text="hi", start=0, end=1)])
bare = run_analysis(tiny, empty_deck, None, source_video="t.mp4", source_slides="d.pdf")
assert bare.metrics is None
for fn in (vis.pace_over_time, vis.events_timeline, vis.pause_histogram, vis.fillers_by_word,
           vis.findings_by_criterion, vis.font_per_slide):
    assert fn(bare) is None, fn.__name__
assert vis.slide_health_donut(bare) is not None          # one image-only slide is still a valid donut
assert vis.slide_timeline(bare) is None                  # nothing matched

shutil.rmtree(work, ignore_errors=True)
print("All checks passed")
