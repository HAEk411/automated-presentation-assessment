import re

from config import (AMBIGUOUS_WORDS, FILLER_PHRASES, FILLER_WORDS,
                    PAUSE_THRESHOLD_SECONDS, WINDOW_SECONDS)
from schemas.speech import (FillerInstance, Pause, SpeechMetrics,
                            Transcript, WindowRate)


class SpeechMetricsError(Exception):
    pass


def _norm(text: str) -> str:
    return re.sub(r"[^a-z']", "", text.lower())


def _segment_id_at(t: Transcript, time: float) -> str:
    """Evidence link: which segment contains this moment (nearest if none)."""
    for s in t.segments:
        if s.start <= time <= s.end:
            return s.id
    return min(t.segments, key=lambda s: abs(s.start - time)).id


def compute_speech_metrics(t: Transcript) -> SpeechMetrics:
    words = t.words
    if len(words) < 2:
        raise SpeechMetricsError("Not enough word-level timestamps to compute metrics.")

    # Speaking rate: words / minutes, from first word start to last word end.
    span = words[-1].end - words[0].start
    minutes = span / 60
    wpm = len(words) / minutes

    # Coarse windows, so the user can see pace change over time.
    windows = []
    start = words[0].start
    while start < words[-1].end:
        end = min(start + WINDOW_SECONDS, words[-1].end)
        if end - start >= 10:
            count = sum(1 for w in words if start <= w.start < end)
            windows.append(WindowRate(start=round(start, 2), end=round(end, 2),
                                      wpm=round(count / ((end - start) / 60), 1)))
        start += WINDOW_SECONDS

    # Fillers: phrases first, then single words. Ambiguous words are only counted separately.
    tokens = [_norm(w.text) for w in words]
    fillers, ambiguous = [], {}
    i = 0
    while i < len(tokens):
        matched = False
        for phrase in FILLER_PHRASES:
            n = len(phrase)
            if tuple(tokens[i:i + n]) == phrase:
                fillers.append(FillerInstance(text=" ".join(phrase), start=words[i].start,
                                              segment_id=_segment_id_at(t, words[i].start)))
                i += n
                matched = True
                break
        if matched:
            continue
        if tokens[i] in FILLER_WORDS:
            fillers.append(FillerInstance(text=tokens[i], start=words[i].start,
                                          segment_id=_segment_id_at(t, words[i].start)))
        elif tokens[i] in AMBIGUOUS_WORDS:
            ambiguous[tokens[i]] = ambiguous.get(tokens[i], 0) + 1
        i += 1

    # Pauses: gaps between consecutive words.
    pauses = []
    for a, b in zip(words, words[1:]):
        gap = b.start - a.end
        if gap >= PAUSE_THRESHOLD_SECONDS:
            pauses.append(Pause(
                start=round(a.end, 2), end=round(b.start, 2), duration=round(gap, 2),
                after_punctuation=a.text.strip()[-1:] in ".,;:?!…",
                segment_id=_segment_id_at(t, a.end)))

    return SpeechMetrics(
        word_count=len(words),
        speaking_seconds=round(span, 2),
        wpm=round(wpm, 1),
        window_wpm=windows,
        fillers=fillers,
        fillers_per_minute=round(len(fillers) / minutes, 2),
        ambiguous_counts=ambiguous,
        pauses=pauses,
        total_pause_seconds=round(sum(p.duration for p in pauses), 2),
        longest_pause_seconds=max((p.duration for p in pauses), default=0.0),
        mid_phrase_pause_count=sum(1 for p in pauses if not p.after_punctuation),
        limitations=[
            "Word timestamps are approximate, so pause lengths are estimates.",
            "Whisper may omit 'um/uh', so filler counts are likely underestimates.",
            "'you know' and 'I mean' are counted even when used literally.",
            "Ambiguous words (like, so, ...) are listed but not counted as fillers.",
        ],
    )