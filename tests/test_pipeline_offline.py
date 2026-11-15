"""End-to-end run of everything except Groq: real FFmpeg, real PDF/PPTX, a fake transcriber."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pymupdf
from pptx import Presentation

import pipeline.slides_loader as slides_loader
from pipeline.assessment import MockProvider
from pipeline.orchestrator import PipelineError, run_pipeline
from schemas.speech import Segment, Transcript, Word

if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
    print("SKIPPED: ffmpeg/ffprobe not installed")
    sys.exit(0)

work = Path(tempfile.mkdtemp(prefix="e2e_"))

# 1. a 6-second test video with a tone as audio
video = work / "talk.mp4"
subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=duration=6:size=320x240:rate=10",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-shortest",
                "-pix_fmt", "yuv420p", str(video)], capture_output=True, check=True)

# 2. a matching PDF and PPTX
pdf = work / "deck.pdf"
doc = pymupdf.open()
page = doc.new_page(width=960, height=540)
page.insert_text((50, 100), "Factory layout optimization", fontsize=36)
page = doc.new_page(width=960, height=540)
page.insert_text((50, 100), "Bottleneck found at thirty percent demand", fontsize=28)
doc.save(pdf)

pptx = work / "deck.pptx"
prs = Presentation()
for title in ["Factory layout optimization", "Bottleneck found at thirty percent demand"]:
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = title
prs.save(pptx)

# 3. fake transcriber: no network
texts = ["Factory layout optimization starts with observing the real factory.",
         "We found a bottleneck at thirty percent more demand."]
def fake_transcribe(audio_path):
    assert Path(audio_path).exists() and Path(audio_path).stat().st_size > 1000
    words, t = [], 0.2
    for text in texts:
        for w in text.split():
            words.append(Word(text=w, start=t, end=t + 0.3)); t += 0.4
        t += 0.9
    segs = [Segment(id="seg_0", text=texts[0], start=0.2, end=3.5),
            Segment(id="seg_1", text=texts[1], start=3.6, end=6.0)]
    return Transcript(text=" ".join(texts), duration=6.0, segments=segs, words=words)

steps = []
def progress(stage, fraction, message):
    steps.append(stage)

# --- PDF path ---------------------------------------------------------------------------------------
r = run_pipeline(video, pdf, work / "run_pdf", MockProvider(), progress, fake_transcribe,
                 video_label="my talk.mp4", slides_label="my deck.pdf")
assert r.source_video == "my talk.mp4" and r.source_slides == "my deck.pdf"
assert len(r.deck.slides) == 2 and r.deck.slides[0].image_path
assert Path(r.deck.slides[0].image_path).exists()
assert r.alignment.matched_segment_ratio == 1.0, r.alignment
assert [a.slide_number for a in r.alignment.segments] == [1, 2]
assert not (work / "run_pdf" / "audio.wav").exists(), "audio must be deleted after transcription"
assert steps[0] == "slides" and steps.index("transcription") < steps.index("assessment")
assert set(r.timings) >= {"slides", "audio", "transcription", "metrics", "alignment", "assessment"}

# --- PPTX path through LibreOffice (when installed) ------------------------------------------
if shutil.which("soffice") or shutil.which("libreoffice"):
    r = run_pipeline(video, pptx, work / "run_pptx", None, None, fake_transcribe)
    assert len(r.deck.slides) == 2 and r.deck.slides[0].image_path, "expected rendered slides"
    assert r.deck.source_name == "deck.pptx"
    assert any("LibreOffice" in w for w in r.warnings)

# --- PPTX path, text-only fallback ---------------------------------------------------------------
original = slides_loader._convert_with_libreoffice
slides_loader._convert_with_libreoffice = lambda *_: (None, "LibreOffice was not found")
r = run_pipeline(video, pptx, work / "run_pptx_text", None, None, fake_transcribe)
slides_loader._convert_with_libreoffice = original
assert len(r.deck.slides) == 2 and r.deck.slides[0].image_path is None
assert "Factory layout" in r.deck.slides[0].text
assert any("text only" in w for w in r.warnings), r.warnings
assert any("skipped" in w for w in r.warnings)            # provider=None is reported

# --- failures are clear, early, and name their stage -----------------------------------------
def expect_error(stage, video_path, slides_path):
    try:
        run_pipeline(video_path, slides_path, work / "run_err", MockProvider(), None, fake_transcribe)
    except PipelineError as e:
        assert e.stage == stage, (e.stage, e.message)
        return e.message
    raise AssertionError(f"expected a {stage} error")

bad_slides = work / "bad.pdf"; bad_slides.write_text("not a pdf")
expect_error("Slides", video, bad_slides)
txt = work / "slides.txt"; txt.write_text("x")
expect_error("Slides", video, txt)
fake_video = work / "fake.mp4"; fake_video.write_text("not a video")
expect_error("Video", fake_video, pdf)
assert "Unsupported" in expect_error("Video", txt, pdf)

shutil.rmtree(work, ignore_errors=True)
print("All checks passed")
