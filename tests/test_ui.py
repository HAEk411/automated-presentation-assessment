"""UI tests with Streamlit's headless harness: landing page, every dashboard section, navigation,
the upload -> Analyze flow (only the Groq transcriber and model are replaced), saved reports, errors."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pymupdf
from streamlit.testing.v1 import AppTest

import config
import pipeline.groq_provider as groq_provider
import pipeline.orchestrator as orchestrator
from pipeline.assessment import AssessmentError
from pipeline.orchestrator import run_analysis
from pipeline.slides_loader import load_slides
from schemas.assessment import Evidence, Finding, LLMAssessment
from schemas.report import Report
from schemas.speech import Segment, Transcript, Word

APP = str(Path(__file__).resolve().parent.parent / "app.py")
NAV = ["Summary", "Speech", "Explanation", "Slides", "Transcript", "Reliability"]
work = Path(tempfile.mkdtemp(prefix="ui_"))


def page_text(at) -> str:
    parts = [e.value for e in at.markdown] + [e.value for e in at.caption] + \
            [e.value for e in at.subheader] + [e.value for e in at.info] + [e.value for e in at.warning]
    parts += [f"{m.label} {m.value}" for m in at.metric]
    return "\n".join(str(p) for p in parts)


# ---- sample data: a real PDF (dense slide, small-font slide, normal slide), a transcript, findings ----
pdf = work / "deck.pdf"
doc = pymupdf.open()
p = doc.new_page(width=960, height=540); p.insert_text((50, 100), "Factory layout optimization", fontsize=36)
p = doc.new_page(width=960, height=540); p.insert_textbox(pymupdf.Rect(30, 30, 930, 500), " ".join(["word"] * 120), fontsize=10)
p = doc.new_page(width=960, height=540); p.insert_text((50, 100), "Bottleneck at thirty percent demand", fontsize=30)
doc.save(pdf)
deck = load_slides(pdf, work / "deckrun")

texts = ["Factory layout optimization starts with the real factory.", "Machines travel long distances every day.",
         "A bottleneck appears at thirty percent more demand costing $5.", "The new layout removes that bottleneck."]
words, t0 = [], 0.0
for text in texts:
    for w in text.split():
        words.append(Word(text=w, start=t0, end=t0 + 0.4)); t0 += 0.5
    t0 += 1.0
segments = [Segment(id=f"seg_{i}", text=x, start=i * 6.0, end=i * 6.0 + 5) for i, x in enumerate(texts)]
transcript = Transcript(text=" ".join(texts), duration=24, segments=segments, words=words)


class FakeModel:
    name = "fake-model"
    def assess(self, transcript, deck):
        return LLMAssessment(findings=[
            Finding(criterion="opening", kind="strength", observation="Clear opening on the topic.",
                    evidence=Evidence(quote="Factory layout optimization", segment_ids=["seg_0", "seg_1"]),
                    confidence="high"),
            Finding(criterion="structure", kind="improvement", observation="Transitions are missing.",
                    evidence=Evidence(quote="A bottleneck appears", segment_ids=["seg_2"]),
                    recommendation="Add a sentence linking each point to the next.", confidence="high"),
            Finding(criterion="conclusion", kind="insufficient_evidence", observation="Too short to judge.",
                    confidence="low")])


report = run_analysis(transcript, deck, FakeModel(), source_video="talk.mp4", source_slides="deck.pdf")
assert len(report.findings) == 2 and report.findings[1].confidence == "low", "calibration should apply"

# ---- 1. landing page -------------------------------------------------------------------------------------
at = AppTest.from_file(APP, default_timeout=30)
at.run()
assert not at.exception, at.exception
assert any("Presentation Skills Assessment" in t.value for t in at.title)
assert any(b.label == "Analyze presentation" and b.disabled for b in at.button)
assert len(at.segmented_control) == 0, "no report navigation before an analysis"
assert at.checkbox[0].value is True, "content assessment defaults to on"
assert not any("Mock" in str(e.value) for e in at.markdown), "mock mode must not appear in the UI"

# ---- 2. every dashboard section renders, and navigation edge cases -------------------------------------
at.session_state["report"] = report
at.run()
assert not at.exception, [e.value for e in at.exception]
assert at.segmented_control[0].options == NAV
text = page_text(at)
assert "Speaking pace" in text and "Slides flagged" in text and "What went well" in text
assert "Add a sentence linking each point to the next." in "\n".join(e.value for e in at.info)

assert "Slide health" in text and "Findings by criterion" in text and "Pace vs typical range" in text
expected = {NAV[1]: ["Pace over time", "Filler words", "What the numbers mean"],
            NAV[2]: ["Opening", "Structure", "Lowered to low"],   # the calibration note is displayed
            NAV[3]: ["Speech vs slides", "Slide by slide", "Dense text"],
            NAV[4]: ["Showing 4 of 4 segments", "\\$5"],              # dollar sign escaped
            NAV[5]: ["How to read this report", "Limitations of this report"]}
for section, needles in expected.items():
    at.segmented_control[0].set_value(section).run()
    assert not at.exception, (section, [e.value for e in at.exception])
    text = page_text(at)
    for needle in needles:
        assert needle in text, (section, needle)

at.segmented_control[0].set_value(NAV[4]).run()                    # transcript search filters segments
assert at.text_input[0].label == "Search the transcript"
at.text_input[0].set_value("bottleneck").run()
assert not at.exception
assert "Showing 2 of 4 segments" in page_text(at)
assert any("●" in e.value for e in at.markdown), "cited segments are marked"

at.segmented_control[0].set_value(None).run()                       # deselecting falls back to Summary
assert not at.exception and "What went well" in page_text(at)

# ---- 2b. the richer sample (fillers, pauses, matched slides): every section and chart renders ----
from tests.sample_data import build_sample_report
rich, _ = build_sample_report(work / "rich")
at = AppTest.from_file(APP, default_timeout=60); at.session_state["report"] = rich; at.run()
assert not at.exception, [e.value for e in at.exception]
charts_seen = {}
for section in NAV:
    at.segmented_control[0].set_value(section).run()
    assert not at.exception, (section, [e.value for e in at.exception])
    charts_seen[section] = len(at.get("vega_lite_chart"))
assert charts_seen["Summary"] == 3 and charts_seen["Speech"] == 4, charts_seen
assert charts_seen["Slides"] == 4 and charts_seen["Explanation"] == 0, charts_seen   # donut, words, font, gantt
at.segmented_control[0].set_value("Slides").run()
at.toggle[0].set_value(True).run()                                    # per-segment alignment table
assert not at.exception

# ---- 3. a report with the assessment off, and one with no metrics ----------------------------------
off = run_analysis(transcript, deck, None, source_video="talk.mp4", source_slides="deck.pdf")
at = AppTest.from_file(APP, default_timeout=30); at.session_state["report"] = off; at.run()
assert not at.exception and "content assessment is not part of this report" in page_text(at)
assert "Content assessment was skipped" not in page_text(at), "no duplicate warning"
for section in NAV:
    at.segmented_control[0].set_value(section).run()
    assert not at.exception, (section, [e.value for e in at.exception])
tiny = Transcript(text="x", duration=1, words=[], segments=[Segment(id="seg_0", text="hi there", start=0, end=1)])
bare = run_analysis(tiny, deck, None, source_video="t.mp4", source_slides="d.pdf")
at = AppTest.from_file(APP, default_timeout=30); at.session_state["report"] = bare; at.run()
at.segmented_control[0].set_value(NAV[1]).run()
assert not at.exception and "Delivery metrics are unavailable" in page_text(at)

# ---- 4. "New analysis" returns to the landing page --------------------------------------------------
at = AppTest.from_file(APP, default_timeout=30); at.session_state["report"] = report; at.run()
next(b for b in at.button if "New analysis" in b.label).click().run()
assert not at.exception and any(b.label == "Analyze presentation" for b in at.button)

# ---- 5. upload -> Analyze -> dashboard (needs FFmpeg) ----------------------------------------------
if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
    print("All checks passed (upload flow skipped: ffmpeg not installed)")
    sys.exit(0)

video = work / "talk.mp4"
subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=duration=4:size=320x240:rate=10",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-shortest",
                "-pix_fmt", "yuv420p", str(video)], capture_output=True, check=True)

defaults = list(orchestrator.run_pipeline.__defaults__)   # (progress, transcribe_fn, video_label, slides_label)
defaults[1] = lambda audio_path: transcript
orchestrator.run_pipeline.__defaults__ = tuple(defaults)
groq_provider.GroqProvider = FakeModel                     # the app builds GroqProvider(); use a stand-in


def upload_and_analyze(video_bytes, slides_name, slides_bytes, include=True):
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.checkbox[0].set_value(include)
    at.file_uploader[0].upload("my talk.mp4", video_bytes, "video/mp4")
    at.file_uploader[1].upload(slides_name, slides_bytes, "application/pdf")
    at.run()
    button = next(b for b in at.button if b.label == "Analyze presentation")
    assert not button.disabled
    button.click().run()
    return at


at = upload_and_analyze(video.read_bytes(), "my deck.pdf", pdf.read_bytes())
assert not at.exception, [e.value for e in at.exception]
assert not at.error, [e.value for e in at.error]
result = at.session_state["report"]
assert result.source_video == "my talk.mp4" and result.source_slides == "my deck.pdf"
assert result.provider == "fake-model" and len(at.segmented_control) == 1, "dashboard shown after analysis"
leftover = [q.name for q in Path(at.session_state["work_dir"]).iterdir()]
assert not any(n.startswith("input_") or n == "audio.wav" for n in leftover), leftover

at = upload_and_analyze(video.read_bytes(), "deck.pdf", pdf.read_bytes(), include=False)
assert not at.exception and at.session_state["report"].provider is None

at = upload_and_analyze(video.read_bytes(), "deck.pdf", b"not a pdf")          # corrupt slides
assert any("Slides problem" in e.value for e in at.error), [e.value for e in at.error]
assert at.session_state["report"] is None and len(at.segmented_control) == 0

class NoKey:
    def __init__(self):
        raise AssessmentError("GROQ_API_KEY is missing. Add it to your .env file.")
groq_provider.GroqProvider = NoKey
at = upload_and_analyze(video.read_bytes(), "deck.pdf", pdf.read_bytes())
assert any("GROQ_API_KEY is missing" in e.value for e in at.error), [e.value for e in at.error]
at = upload_and_analyze(video.read_bytes(), "deck.pdf", pdf.read_bytes(), include=False)
assert not at.error

# ---- 6. open a saved report -----------------------------------------------------------------------------
at = AppTest.from_file(APP, default_timeout=30); at.run()
at.file_uploader[-1].upload("saved.json", report.model_dump_json().encode(), "application/json")
at.run()
assert not at.exception and isinstance(at.session_state["report"], Report) and len(at.segmented_control) == 1
at = AppTest.from_file(APP, default_timeout=30); at.run()
at.file_uploader[-1].upload("bad.json", b"{not json", "application/json"); at.run()
assert any("Could not open that report" in e.value for e in at.error)

shutil.rmtree(work, ignore_errors=True)
print("All checks passed")
