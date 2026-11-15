from pipeline.alignment import compute_alignment
from schemas.slides import SlideDeck, SlideInfo
from schemas.speech import Segment, Transcript


def slide(n, text):
    return SlideInfo(slide_number=n, text=text, word_count=len(text.split()), body_font_pt=20,
                     text_area_ratio=0.1, image_count=0, flags=[], image_path=None)


deck = SlideDeck(source_name="d.pdf", limitations=[], slides=[
    slide(1, "Quarterly revenue growth drivers\nNew enterprise customers\nLower churn in retail"),
    slide(2, "Hiring plan\nTwelve engineers by September\nTwo designers"),
    slide(3, "Risks\nSupply delays\nCurrency exposure"),
    slide(4, ""),
])
segs = [
    # copies slide 1 almost word for word -> matched + reading
    "Quarterly revenue growth drivers are new enterprise customers and lower churn in retail",
    # paraphrases slide 2: shares content words but not 3-word sequences -> matched, not reading
    "We will hire engineers and designers, twelve of them by September",
    # unrelated -> no match
    "Thanks everyone, I enjoyed presenting this today with you all",
    # back to slide 1 and mostly repeats its wording -> reading, and breaks the forward order
    "Remember the new enterprise customers and lower churn",
]
t = Transcript(text="x", duration=40, words=[],
               segments=[Segment(id=f"seg_{i}", text=s, start=i * 10, end=i * 10 + 9)
                         for i, s in enumerate(segs)])
r = compute_alignment(t, deck)
by_id = {a.segment_id: a for a in r.segments}

assert by_id["seg_0"].slide_number == 1 and by_id["seg_0"].reads_slide, by_id["seg_0"]
assert by_id["seg_1"].slide_number == 2 and not by_id["seg_1"].reads_slide, by_id["seg_1"]
assert by_id["seg_2"].slide_number is None, by_id["seg_2"]
assert by_id["seg_3"].slide_number == 1 and by_id["seg_3"].reads_slide, by_id["seg_3"]
assert r.matched_segment_ratio == 0.75, r.matched_segment_ratio
assert r.unmatched_slides == [3], r.unmatched_slides     # slide 4 has no text, so it is excluded
assert r.order_consistency == 0.5, r.order_consistency  # 1->2 forward, 2->1 backward
assert r.reading_ratio == 0.5, r.reading_ratio          # 22 of 44 spoken words
assert r.experimental
print("All checks passed")
