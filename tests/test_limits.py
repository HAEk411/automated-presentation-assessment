"""Prompt budget, friendly provider errors, and the mismatched-slides warning."""
from pipeline.assessment import AssessmentError
from pipeline.orchestrator import (PROMPT_SLIDE_CHAR_BUDGET, deck_for_prompt, friendly_groq_error,
                                   run_analysis)
from schemas.slides import SlideDeck, SlideInfo
from schemas.speech import Segment, Transcript, Word


def slide(n, text):
    return SlideInfo(slide_number=n, text=text, word_count=len(text.split()), body_font_pt=20,
                     text_area_ratio=0.1, image_count=0, flags=[], image_path=None)


# --- a 60-slide deck is trimmed to the budget; the report's own deck is untouched -----------------------
big = SlideDeck(source_name="big.pdf", limitations=[], slides=[slide(i, "word " * 300) for i in range(1, 61)])
trimmed = deck_for_prompt(big)
total = sum(len(s.text) for s in trimmed.slides)
assert total <= PROMPT_SLIDE_CHAR_BUDGET + 60, total
assert len(trimmed.slides) == 60 and trimmed.slides[0].slide_number == 1
assert len(big.slides[0].text) > 1000, "original deck must keep its full text"
small = deck_for_prompt(SlideDeck(source_name="s.pdf", limitations=[], slides=[slide(1, "x " * 500)]))
assert len(small.slides[0].text) == 400            # few slides: the per-slide maximum applies

# --- raw provider errors become advice ------------------------------------------------------------------
assert "free-tier limit" in friendly_groq_error("Error code: 429 - rate limit reached for model")
assert "free-tier limit" in friendly_groq_error("Request too large for model on tokens per minute (TPM)")
assert friendly_groq_error("Groq request failed: invalid api key") == "Groq request failed: invalid api key"


class RateLimited:
    name = "x"
    def assess(self, transcript, deck):
        raise AssessmentError("Groq request failed: Error code: 429 - rate limit")


texts = ["Factory floors move fast today.", "Machines travel long distances daily.",
         "Congestion builds near the exits.", "Better layouts reduce waiting time."]
words, t = [], 0.0
for text in texts:
    for w in text.split():
        words.append(Word(text=w, start=t, end=t + 0.3)); t += 0.4
segments = [Segment(id=f"seg_{i}", text=x, start=i * 3.0, end=i * 3.0 + 2.5) for i, x in enumerate(texts)]
transcript = Transcript(text=" ".join(texts), duration=12, segments=segments, words=words)
unrelated = SlideDeck(source_name="d.pdf", limitations=[],
                      slides=[slide(1, "Optical character recognition pipeline detector recognizer boxes")])

report = run_analysis(transcript, unrelated, RateLimited(), source_video="v.mp4", source_slides="d.pdf")
assert report.metrics is not None and report.provider is None
assert any("free-tier limit" in w for w in report.warnings), report.warnings
assert any("matching pair" in w for w in report.warnings), report.warnings

# matching slides produce no mismatch warning
matching = SlideDeck(source_name="d.pdf", limitations=[], slides=[slide(1,
    "Factory floors move fast today. Machines travel long distances daily. "
    "Congestion builds near the exits. Better layouts reduce waiting time.")])
ok = run_analysis(transcript, matching, None, source_video="v.mp4", source_slides="d.pdf")
assert not any("matching pair" in w for w in ok.warnings), ok.warnings
print("All checks passed")
