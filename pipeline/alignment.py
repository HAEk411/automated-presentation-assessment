"""Experimental speech-to-slide alignment, based only on text overlap.

No video analysis is involved: each transcript segment is matched to the slide whose
text shares the most content words with it. This is a heuristic, so the result is always
labelled experimental and every threshold is a named constant below.
"""
import re
from difflib import SequenceMatcher

from schemas.alignment import AlignmentResult, SegmentAlignment
from schemas.slides import SlideDeck
from schemas.speech import Transcript

MIN_SHARED_TOKENS = 3             # a match needs at least this many shared content words
MATCH_THRESHOLD = 0.34            # share of a segment's content words that must appear on the slide
READING_SEQUENCE_THRESHOLD = 0.7  # key words found on the slide in the same order = "reading"
MIN_WORDS_FOR_READING = 5         # shorter segments are never labelled as reading
MIN_KEY_WORDS_FOR_READING = 3

STOPWORDS = {
    "the", "and", "for", "are", "but", "not", "you", "all", "can", "has", "have", "was",
    "were", "this", "that", "with", "from", "they", "their", "them", "then", "than", "what",
    "when", "which", "who", "how", "why", "its", "it's", "our", "your", "his", "her", "she",
    "him", "will", "would", "could", "should", "about", "into", "also", "just", "more",
    "some", "such", "these", "those", "there", "here", "out", "off", "over", "one", "two",
    "very", "each", "any", "may", "now", "next", "first", "like", "get", "got", "let",
}


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def _key_words(words: list[str]) -> list[str]:
    """Content words in their original order (short and common words removed)."""
    return [w for w in words if len(w) > 2 and w not in STOPWORDS]


def _ordered_ratio(segment_seq: list[str], slide_seq: list[str]) -> float:
    """Share of the segment's key words that also appear on the slide in the same order."""
    if not segment_seq:
        return 0.0
    matcher = SequenceMatcher(None, segment_seq, slide_seq, autojunk=False)
    return sum(block.size for block in matcher.get_matching_blocks()) / len(segment_seq)


def compute_alignment(transcript: Transcript, deck: SlideDeck) -> AlignmentResult:
    slide_data = []
    for s in deck.slides:
        seq = _key_words(_words(s.text))
        slide_data.append((s.slide_number, set(seq), seq))

    results = []
    for seg in transcript.segments:
        words = _words(seg.text)
        seg_seq = _key_words(words)
        content = set(seg_seq)

        best = None  # (score, -slide_size, slide_number, slide_sequence)
        for number, s_content, s_seq in slide_data:
            shared = len(content & s_content)
            if shared < MIN_SHARED_TOKENS or not content:
                continue
            candidate = (shared / len(content), -len(s_content), number, s_seq)
            if best is None or candidate[:2] > best[:2]:  # ties go to the smaller, more specific slide
                best = candidate

        matched = best is not None and best[0] >= MATCH_THRESHOLD
        sequence_ratio = _ordered_ratio(seg_seq, best[3]) if matched else 0.0
        reads = (matched and len(words) >= MIN_WORDS_FOR_READING
                 and len(seg_seq) >= MIN_KEY_WORDS_FOR_READING
                 and sequence_ratio >= READING_SEQUENCE_THRESHOLD)

        results.append(SegmentAlignment(
            segment_id=seg.id,
            slide_number=best[2] if matched else None,
            overlap_score=round(best[0], 2) if best else 0.0,
            sequence_ratio=round(sequence_ratio, 2),
            reads_slide=reads,
        ))

    seg_words = {seg.id: len(_words(seg.text)) for seg in transcript.segments}
    total_words = sum(seg_words.values())
    reading_words = sum(seg_words[r.segment_id] for r in results if r.reads_slide)

    matched_numbers = [r.slide_number for r in results if r.slide_number is not None]
    pairs = list(zip(matched_numbers, matched_numbers[1:]))
    order = round(sum(1 for a, b in pairs if b >= a) / len(pairs), 2) if pairs else None

    slides_with_text = {n for n, content, _ in slide_data if content}
    unmatched = sorted(slides_with_text - set(matched_numbers))

    return AlignmentResult(
        segments=results,
        reading_ratio=round(reading_words / total_words, 2) if total_words else None,
        matched_segment_ratio=round(len(matched_numbers) / len(results), 2) if results else 0.0,
        unmatched_slides=unmatched,
        order_consistency=order,
        limitations=[
            "Experimental: matching uses text overlap only, with no video or slide-change detection.",
            "Slides that are mostly images, charts or diagrams cannot be matched by text.",
            "A high 'reading' share can also mean a scripted talk that matches its own slides.",
            "Low order consistency suggests the matches are unreliable or the speaker jumped around.",
        ],
    )
