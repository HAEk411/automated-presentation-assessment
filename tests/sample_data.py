"""A realistic sample report for chart and UI tests: fillers, pauses, matched slides, findings."""
from pathlib import Path

import pymupdf

from pipeline.orchestrator import run_analysis
from pipeline.slides_loader import load_slides
from schemas.assessment import Evidence, Finding, LLMAssessment
from schemas.report import Report
from schemas.speech import Segment, Transcript, Word

SENTENCES = [
    "Today I will show how factory layout optimization reduces travel distance.",
    "Quarterly revenue growth comes from new enterprise customers and lower churn.",
    "um so the first step is that the system observes the real factory floor.",
    "Machines move along long routes and this creates congestion near the exits.",
    "Our model tests many arrangements and scores every feasible layout.",
    "uh the proposed layout removes the bottleneck when demand grows thirty percent.",
    "Hiring plan, twelve engineers by September and two designers.",
    "In short, better layouts mean less waiting and faster delivery.",
]


class SampleModel:
    name = "sample-model"

    def assess(self, transcript, deck):
        def finding(criterion, kind, obs, quote, ids, rec="", conf="medium"):
            return Finding(criterion=criterion, kind=kind, observation=obs, recommendation=rec,
                           evidence=Evidence(quote=quote, segment_ids=ids), confidence=conf)
        return LLMAssessment(findings=[
            finding("opening", "strength", "The opening states the topic and the benefit.",
                    "factory layout optimization reduces travel distance", ["seg_0", "seg_1"], conf="high"),
            finding("structure", "improvement", "The talk jumps between topics without transitions.",
                    "Quarterly revenue growth", ["seg_1", "seg_6"],
                    "Add one sentence that links each section to the next.", "medium"),
            finding("coherence", "strength", "Ideas follow from problem to solution.",
                    "creates congestion", ["seg_3", "seg_5"], conf="medium"),
            finding("explanation", "improvement", "The scoring step is named but not explained.",
                    "scores every feasible layout", ["seg_4"], "Explain what the score measures.", "medium"),
            finding("examples_evidence", "strength", "A concrete figure supports the claim.",
                    "thirty percent", ["seg_5"], conf="medium"),
            finding("conclusion", "improvement", "The closing line repeats a claim instead of a call to action.",
                    "better layouts mean less waiting", ["seg_7"], "End with the decision you want.", "low")])


def build_sample_report(work_dir: Path) -> tuple[Report, Path]:
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    pdf = work_dir / "sample_deck.pdf"
    doc = pymupdf.open()
    for text, size in [("Factory layout optimization", 36), ("Quarterly revenue growth\nNew enterprise customers\nLower churn in retail", 28),
                       (" ".join(["data"] * 110), 10), ("Hiring plan\nTwelve engineers by September\nTwo designers", 11),
                       ("Better layouts", 34)]:
        page = doc.new_page(width=960, height=540)
        page.insert_textbox(pymupdf.Rect(40, 40, 920, 500), text, fontsize=size)
    doc.save(pdf)
    deck = load_slides(pdf, work_dir / "deck")

    words, segments, t = [], [], 0.0
    for i, sentence in enumerate(SENTENCES):
        start = t
        for w in sentence.split():
            words.append(Word(text=w, start=round(t, 2), end=round(t + 0.32, 2)))
            t += 0.40
            if w in ("um", "uh") or (i == 3 and w == "and"):
                t += 0.9 if i == 3 else 0.1       # a mid-phrase hesitation
        segments.append(Segment(id=f"seg_{i}", text=sentence, start=round(start, 2), end=round(t, 2)))
        t += 1.4                                   # natural pause between sentences
    transcript = Transcript(text=" ".join(SENTENCES), duration=round(t, 1), segments=segments, words=words)
    report = run_analysis(transcript, deck, SampleModel(), source_video="talk.mp4", source_slides="sample_deck.pdf")
    return report, pdf
