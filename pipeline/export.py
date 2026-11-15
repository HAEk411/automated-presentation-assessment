"""Report -> Markdown. Pure formatting: it adds no analysis of its own."""
from pipeline.report import fmt_time
from schemas.report import Report, ReportFinding

CRITERIA_ORDER = ["opening", "structure", "coherence", "explanation",
                  "examples_evidence", "conclusion"]
CRITERION_LABELS = {"opening": "Opening", "structure": "Structure", "coherence": "Coherence",
                    "explanation": "Explanation", "examples_evidence": "Examples and evidence",
                    "conclusion": "Conclusion"}


def finding_location(f: ReportFinding) -> str:
    where = f"{fmt_time(f.start)}-{fmt_time(f.end)}" if f.start is not None else "n/a"
    if f.evidence.slide_numbers:
        where += ", slide " + ", ".join(str(n) for n in f.evidence.slide_numbers)
    return where


def _finding_md(f: ReportFinding) -> list[str]:
    icon = "Strength" if f.kind == "strength" else "Improvement"
    lines = [f"- **{CRITERION_LABELS.get(f.criterion, f.criterion)}** ({icon}, "
             f"{finding_location(f)}, confidence: {f.confidence}): {f.observation}"]
    if f.evidence.quote:
        lines.append(f'  - Evidence: "{f.evidence.quote}"')
    if f.recommendation:
        lines.append(f"  - Recommendation: {f.recommendation}")
    if f.confidence_note:
        lines.append(f"  - Note: {f.confidence_note}")
    return lines


def report_to_markdown(r: Report) -> str:
    out = ["# Presentation Assessment Report", "",
           f"- Video: {r.source_video} ({fmt_time(r.duration_seconds)})",
           f"- Slides: {r.source_slides} ({len(r.deck.slides)} slides)",
           f"- Assessment provider: {r.provider or 'none (assessment unavailable)'}",
           f"- Generated: {r.created_at}", ""]
    if r.warnings:
        out += ["## Warnings", ""] + [f"- {w}" for w in r.warnings] + [""]

    out += ["## Strengths", ""]
    out += [line for f in r.strengths for line in _finding_md(f)] or ["- None identified with evidence."]
    out += ["", "## Priority improvements", ""]
    out += [line for f in r.priorities for line in _finding_md(f)] or ["- None identified with evidence."]

    out += ["", "## Delivery", ""]
    out += [f"- **{n.label}:** {n.value}. {n.note}" for n in r.delivery_notes] or \
           ["- Delivery metrics unavailable."]

    out += ["", "## Explanation and structure", ""]
    for criterion in CRITERIA_ORDER:
        for f in (x for x in r.findings if x.criterion == criterion):
            out += _finding_md(f)
    for f in r.not_assessed:
        out.append(f"- **{CRITERION_LABELS.get(f.criterion, f.criterion)}** (not assessed): {f.observation}")
    if r.rejected_count:
        out.append(f"- {r.rejected_count} model finding(s) were discarded because their evidence "
                   "could not be verified.")

    out += ["", "## Slide review", ""]
    if r.slide_flag_summary:
        labels = {"dense_text": "Dense text", "small_text": "Small text",
                  "no_extractable_text": "No extractable text"}
        out += [f"- {labels.get(flag, flag)}: slides {', '.join(map(str, nums))}"
                for flag, nums in r.slide_flag_summary.items()]
    else:
        out.append("- No slides were flagged by the screening checks.")
    out += ["", "| Slide | Words | Body font (pt) | Flags |", "|---|---|---|---|"]
    out += [f"| {s.slide_number} | {s.word_count} | {s.body_font_pt if s.body_font_pt else 'n/a'} "
            f"| {', '.join(s.flags) or '-'} |" for s in r.deck.slides]

    out += ["", "## Speech and slide alignment (experimental)", ""]
    if r.alignment:
        a = r.alignment
        out += [f"- Segments matched to a slide: {a.matched_segment_ratio:.0%}",
                f"- Speech closely following slide wording: "
                f"{f'{a.reading_ratio:.0%}' if a.reading_ratio is not None else 'n/a'}",
                f"- Order consistency: "
                f"{f'{a.order_consistency:.0%}' if a.order_consistency is not None else 'n/a'}",
                f"- Slides never matched: {', '.join(map(str, a.unmatched_slides)) or 'none'}"]
    else:
        out.append("- Unavailable.")

    out += ["", "## Limitations", ""] + [f"- {x}" for x in r.limitations]
    return "\n".join(out) + "\n"
