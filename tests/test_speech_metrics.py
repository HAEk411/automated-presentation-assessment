from pipeline.speech_metrics import compute_speech_metrics
from schemas.speech import Segment, Transcript, Word

words = [Word(text=t, start=s, end=e) for t, s, e in [
    ("So,", 0.0, 0.3), ("um", 0.4, 0.7), ("this", 0.8, 1.0), ("is", 1.0, 1.2),
    ("like", 1.2, 1.4), ("a", 1.4, 1.5), ("test.", 1.5, 2.0),
    ("You", 3.2, 3.4), ("know,", 3.4, 3.7), ("it", 3.7, 3.8), ("works", 4.6, 5.0),
]]
t = Transcript(text="x", duration=5.0, words=words,
               segments=[Segment(id="seg_0", text="x", start=0, end=5)])
m = compute_speech_metrics(t)

assert m.word_count == 11
assert m.wpm == 132.0, m.wpm
assert [f.text for f in m.fillers] == ["um", "you know"], m.fillers
assert m.ambiguous_counts == {"so": 1, "like": 1}, m.ambiguous_counts
assert len(m.pauses) == 2 and m.mid_phrase_pause_count == 1, m.pauses
assert m.longest_pause_seconds == 1.2
print("All checks passed")