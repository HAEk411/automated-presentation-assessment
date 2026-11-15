from pipeline.assessment import MockProvider
from pipeline.export import report_to_markdown
from pipeline.orchestrator import run_analysis
from pipeline.report import calibrate
from schemas.assessment import Evidence, VerifiedFinding
from schemas.slides import SlideDeck, SlideInfo
from schemas.speech import Segment, Transcript, Word

# --- calibration rules ---------------------------------------------------------------
def vf(criterion, conf, ids):
    return VerifiedFinding(criterion=criterion, kind="strength", observation="o", confidence=conf,
                           evidence=Evidence(quote="q", segment_ids=ids), start=0, end=1)

assert calibrate(vf("opening", "high", ["seg_0"])).confidence == "medium"
assert calibrate(vf("opening", "high", ["seg_0", "seg_1"])).confidence == "high"
assert calibrate(vf("structure", "high", ["seg_0"])).confidence == "low"
assert calibrate(vf("structure", "medium", ["seg_0", "seg_1"])).confidence == "medium"
assert calibrate(vf("opening", "low", ["seg_0"])).confidence == "low"      # never raised
assert "Lowered" in calibrate(vf("structure", "high", ["seg_0"])).confidence_note

# --- full analysis on synthetic data (no files, no API) -----------------------------------------
texts = ["Inside a factory every movement matters.", "First the system observes the factory floor.",
         "Layout decisions with data and AI."]
words, t0 = [], 0.0
for text in texts:
    for w in text.split():
        words.append(Word(text=w, start=t0, end=t0 + 0.4)); t0 += 0.5
    t0 += 1.0
segments = [Segment(id=f"seg_{i}", text=x, start=i * 5.0, end=i * 5.0 + 4) for i, x in enumerate(texts)]
transcript = Transcript(text=" ".join(texts), duration=15, segments=segments, words=words)
deck = SlideDeck(source_name="d.pdf", limitations=["deck limitation"], slides=[
    SlideInfo(slide_number=1, text="Factory layout", word_count=2, body_font_pt=20,
              text_area_ratio=0.1, image_count=0, flags=["small_text"], image_path=None)])

report = run_analysis(transcript, deck, MockProvider(), source_video="v.mp4", source_slides="d.pdf")
assert report.provider == "mock"
assert report.metrics and report.metrics.word_count == len(words)
assert report.alignment is not None and report.alignment.experimental
assert len(report.findings) == 2 and len(report.not_assessed) == 1
assert report.slide_flag_summary == {"small_text": [1]}
assert any("deck limitation" in x for x in report.limitations)
assert len(report.limitations) == len(set(report.limitations))   # no duplicates
md = report_to_markdown(report)
for heading in ["## Strengths", "## Priority improvements", "## Delivery", "## Slide review",
                "## Limitations"]:
    assert heading in md, heading
assert report.model_validate_json(report.model_dump_json()) == report   # JSON round trip

# --- a failing provider must not lose the deterministic results -------------------------
class BrokenProvider:
    name = "broken"
    def assess(self, transcript, deck):
        raise RuntimeError("service down")

degraded = run_analysis(transcript, deck, BrokenProvider(), source_video="v.mp4", source_slides="d.pdf")
assert degraded.provider is None and degraded.findings == []
assert degraded.metrics is not None
assert any("service down" in w for w in degraded.warnings), degraded.warnings

# --- too little data: metrics fail softly -------------------------------------------------------
tiny = Transcript(text="x", duration=1, words=[], segments=[Segment(id="seg_0", text="hi there", start=0, end=1)])
soft = run_analysis(tiny, deck, None, source_video="v.mp4", source_slides="d.pdf")
assert soft.metrics is None and any("metrics unavailable" in w for w in soft.warnings)
print("All checks passed")
