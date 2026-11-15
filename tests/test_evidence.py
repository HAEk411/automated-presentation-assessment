from pipeline.evidence import validate_findings
from schemas.assessment import Evidence, Finding, LLMAssessment
from schemas.slides import SlideDeck, SlideInfo
from schemas.speech import Segment, Transcript

transcript = Transcript(
    text="x", duration=9.0, words=[],
    segments=[
        Segment(id="seg_0", text="Inside a factory, every movement matters.", start=0, end=3),
        Segment(id="seg_1", text="The position of machines affects travel distance.", start=3, end=6),
        Segment(id="seg_2", text="A better layout is not enough.", start=6, end=9),
    ])
slide = lambda n: SlideInfo(slide_number=n, text="t", word_count=1, body_font_pt=20,
                            text_area_ratio=0.1, image_count=0, flags=[], image_path=None)
deck = SlideDeck(source_name="d.pdf", slides=[slide(1), slide(2)], limitations=[])


def f(kind="strength", quote="", ids=(), slides=(), rec="", crit="opening"):
    return Finding(criterion=crit, kind=kind, observation="obs", recommendation=rec,
                   confidence="medium",
                   evidence=Evidence(quote=quote, segment_ids=list(ids), slide_numbers=list(slides)))


findings = [
    f(quote="every movement matters", ids=["seg_0"]),                         # 0 ok
    f("improvement", "Inside a factory ... travel distance",
      ["seg_0", "seg_1"], rec="do x", crit="structure"),                      # 1 ok, ellipsis
    f(quote="the model reached ninety percent accuracy", ids=["seg_1"]),      # 2 fabricated quote
    f(quote="every movement matters", ids=["seg_99"]),                        # 3 unknown segment
    f(quote="better layout", ids=["seg_0"]),                                  # 4 quote in wrong segment
    f(quote="better layout", ids=["seg_2"], slides=[9]),                      # 5 unknown slide
    f("improvement", "better layout", ["seg_2"]),                             # 6 no recommendation
    f("insufficient_evidence", crit="examples_evidence"),                     # 7 ok, no evidence needed
]
result = validate_findings(LLMAssessment(findings=findings), transcript, deck, "test")

assert len(result.findings) == 3, [x.observation for x in result.findings]
assert len(result.rejected) == 5
ok0, ok1, ok7 = result.findings
assert (ok0.start, ok0.end) == (0, 3)
assert (ok1.start, ok1.end) == (0, 6)
assert ok7.start is None
for r in result.rejected:
    print(r.reasons)
print("All checks passed")