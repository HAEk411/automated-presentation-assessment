"""Streamlit UI. It collects files, calls the pipeline, and displays the Report. No analysis here."""
import shutil
import tempfile
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from config import MAX_SLIDES, SUPPORTED_VIDEO_EXTENSIONS, TEMP_DIR
from pipeline.assessment import AssessmentError
from pipeline.export import (CRITERIA_ORDER, CRITERION_LABELS, finding_location,
                             report_to_markdown)
from pipeline.groq_provider import GroqProvider
from pipeline.orchestrator import MAX_DURATION_SECONDS, PipelineError, run_pipeline
from pipeline.report import WPM_REFERENCE_RANGE, fmt_time
from pipeline.slides_loader import SUPPORTED_SLIDE_EXTENSIONS
from schemas.report import Report, ReportFinding

MAX_VIDEO_MB = 500   # local caps: the video and slide files never go to Groq, only audio and text
MAX_SLIDES_MB = 50
SKIPPED_WARNING = "Content assessment was skipped."

NAV = ["📊 Summary", "🎤 Speech", "🧠 Explanation", "🖼️ Slides", "📝 Transcript", "ℹ️ Reliability"]
SHORT_CRITERIA = {"opening": "Opening", "structure": "Structure", "coherence": "Coherence",
                  "explanation": "Explanation", "examples_evidence": "Examples", "conclusion": "Conclusion"}
CONFIDENCE_COLOR = {"high": "green", "medium": "blue", "low": "gray"}
FLAG_BADGES = {"dense_text": ("Dense text", "orange"), "small_text": ("Small text", "orange"),
               "no_extractable_text": ("No text found", "red"), "ocr_text": ("Read with OCR", "blue")}


# ------------------------------------------------------------------------------ helpers
def safe(text: str) -> str:
    """Streamlit renders $...$ as math; escape it so quotes and observations show as written."""
    return text.replace("$", "\\$")


def badge(text: str, color: str = "gray") -> str:
    return f":{color}-badge[{text}]"


def clear_results() -> None:
    work_dir = st.session_state.pop("work_dir", None)
    if work_dir:
        shutil.rmtree(work_dir, ignore_errors=True)
    st.session_state["report"] = None


def kpi(column, label: str, value: str, caption: str = "") -> None:
    with column.container(border=True):
        st.metric(label, value)
        if caption:
            st.markdown(caption)


def pace_badge(wpm: float) -> str:
    low, high = WPM_REFERENCE_RANGE
    if wpm < low:
        return badge("Slower than typical", "orange")
    if wpm > high:
        return badge("Faster than typical", "orange")
    return badge("Typical range", "green")


def visible_warnings(r: Report) -> list[str]:
    return [w for w in r.warnings if w != SKIPPED_WARNING]


def count_flagged(r: Report, *flags: str) -> int:
    return len({n for flag in flags for n in r.slide_flag_summary.get(flag, [])})


# ------------------------------------------------------------------------- analysis run
def validate_uploads(video, slides) -> list[str]:
    problems = []
    video_ext, slides_ext = Path(video.name).suffix.lower(), Path(slides.name).suffix.lower()
    if video_ext not in SUPPORTED_VIDEO_EXTENSIONS:
        problems.append(f"Unsupported video type '{video_ext}'. Use: "
                        f"{', '.join(sorted(SUPPORTED_VIDEO_EXTENSIONS))}.")
    if slides_ext not in SUPPORTED_SLIDE_EXTENSIONS:
        problems.append(f"Unsupported slide type '{slides_ext}'. Use PDF or PPTX.")
    if video.size > MAX_VIDEO_MB * 1e6:
        problems.append(f"The video is {video.size / 1e6:.0f} MB; the limit is {MAX_VIDEO_MB} MB.")
    if slides.size > MAX_SLIDES_MB * 1e6:
        problems.append(f"The slides file is {slides.size / 1e6:.0f} MB; the limit is {MAX_SLIDES_MB} MB.")
    return problems


def analyze(video, slides, include_assessment: bool) -> None:
    problems = validate_uploads(video, slides)
    if problems:
        for problem in problems:
            st.error(problem)
        return
    provider = None
    if include_assessment:
        try:
            provider = GroqProvider()
        except AssessmentError as e:
            st.error(f"{e} The key is also needed for transcription.")
            return

    clear_results()
    work_dir = Path(tempfile.mkdtemp(prefix="run_", dir=TEMP_DIR))
    st.session_state["work_dir"] = str(work_dir)
    # Fixed file names: the uploaded name is never used as a path.
    video_path = work_dir / f"input_video{Path(video.name).suffix.lower()}"
    slides_path = work_dir / f"input_slides{Path(slides.name).suffix.lower()}"
    video_path.write_bytes(video.getbuffer())
    slides_path.write_bytes(slides.getbuffer())

    bar = st.progress(0.0, text="Starting...")

    def on_progress(stage: str, fraction: float, message: str) -> None:
        bar.progress(min(fraction, 1.0), text=f"{message}...")

    try:
        report = run_pipeline(video_path, slides_path, work_dir, provider, on_progress,
                              video_label=video.name, slides_label=slides.name)
    except PipelineError as e:
        bar.empty()
        st.error(f"**{e.stage} problem:** {e.message}")
        return
    except Exception as e:
        bar.empty()
        st.error("Something unexpected went wrong.")
        st.exception(e)
        return
    finally:
        video_path.unlink(missing_ok=True)
        slides_path.unlink(missing_ok=True)
    st.session_state["report"] = report
    st.rerun()


# --------------------------------------------------------------------------- landing page
def render_landing() -> None:
    st.title("🎤 Presentation Skills Assessment")
    st.markdown("Upload a recorded English presentation and its slides. You get feedback on how you "
                "**deliver** it, how well you **explain** it, and how your **slides** support you, "
                "with evidence for every point.")

    steps = [("1 · Upload", "Your video and your slides (PDF or PPTX)."),
             ("2 · Analyze", "Short talks usually take under a minute."),
             ("3 · Review", "A dashboard of findings, each with a quote, a time and a slide.")]
    for column, (title, text) in zip(st.columns(3), steps):
        with column.container(border=True):
            st.markdown(f"**{title}**")
            st.caption(text)

    with st.container(border=True):
        left, right = st.columns(2)
        video = left.file_uploader("Presentation video",
                                   type=[e.lstrip(".") for e in sorted(SUPPORTED_VIDEO_EXTENSIONS)])
        left.caption(f"{', '.join(sorted(SUPPORTED_VIDEO_EXTENSIONS))} · up to "
                     f"{MAX_DURATION_SECONDS // 60} minutes")
        slides = right.file_uploader("Slides",
                                     type=[e.lstrip(".") for e in sorted(SUPPORTED_SLIDE_EXTENSIONS)])
        right.caption(f"PDF (recommended) or PPTX · up to {MAX_SLIDES} slides")
        include = st.checkbox("Include the content assessment", value=True,
                              help="A language model judges opening, structure, coherence, explanation, "
                                   "examples and conclusion. Turn it off to get only delivery, slide and "
                                   "alignment results, which are calculated by code.")
        if st.button("Analyze presentation", type="primary", disabled=not (video and slides)):
            analyze(video, slides, include)

    with st.expander("What leaves my computer, and what are the limits?"):
        st.markdown(
            f"- Your **video stays on your computer**. Only its **audio** is sent to Groq to be "
            "transcribed, and the **transcript and slide text** are sent to Groq for the content "
            "assessment.\n"
            "- Uploaded files are deleted after processing; the audio is deleted as soon as it is "
            "transcribed. Slide images stay in a temporary folder until you start a new analysis.\n"
            f"- The size caps ({MAX_VIDEO_MB} MB video, {MAX_SLIDES_MB} MB slides) apply only to your own "
            "computer. What reaches Groq is much smaller: a 10-minute talk gives about 19 MB of audio, "
            "under the 25 MB free-tier upload limit.\n"
            "- The Groq free tier also limits requests per minute and per day. Long talks, large decks "
            "or many runs in a row can be rejected for a while; the app then explains what happened.\n"
            "- Slides without selectable text (for example PDFs made of images) are read with OCR when "
            "OCR support is installed.")
    with st.expander("Open a saved report"):
        saved = st.file_uploader("Report file (.json)", type=["json"], key="saved_report")
        if saved is not None:
            try:
                st.session_state["report"] = Report.model_validate_json(saved.getvalue())
            except Exception as e:
                st.error(f"Could not open that report: {e}")
            else:
                st.rerun()


# ----------------------------------------------------------------------- dashboard header
def render_header(r: Report) -> None:
    left, md_col, json_col, new_col = st.columns([5, 2, 2, 2], vertical_alignment="center")
    with left:
        st.title("Presentation report")
        assessed = f"assessed by {r.provider}" if r.provider else "content assessment off"
        st.caption(f"{r.source_video} · {fmt_time(r.duration_seconds)} · "
                   f"{len(r.deck.slides)} slides · {assessed}")
    md_col.download_button("⬇ Report (.md)", report_to_markdown(r), file_name="presentation_report.md",
                           mime="text/markdown")
    json_col.download_button("⬇ Data (.json)", r.model_dump_json(indent=2),
                             file_name="presentation_report.json", mime="application/json")
    if new_col.button("＋ New analysis"):
        clear_results()
        st.rerun()


# --------------------------------------------------------------------------------- cards
def finding_card(f: ReportFinding, show_criterion: bool = True) -> None:
    with st.container(border=True):
        kind = badge("Strength", "green") if f.kind == "strength" else badge("Improve", "orange")
        criterion = badge(CRITERION_LABELS.get(f.criterion, f.criterion), "violet") if show_criterion else ""
        confidence = badge(f"{f.confidence} confidence", CONFIDENCE_COLOR[f.confidence])
        st.markdown(f"{kind} {criterion} {confidence} :gray[{finding_location(f)}]")
        st.markdown(f"**{safe(f.observation)}**")
        if f.evidence.quote:
            st.caption(f"“{safe(f.evidence.quote)}”")
        if f.recommendation:
            st.info(safe(f.recommendation), icon="💡")
        if f.confidence_note:
            st.caption(f.confidence_note)


# ------------------------------------------------------------------------------- sections
def render_summary(r: Report) -> None:
    for warning in visible_warnings(r):
        st.warning(warning)
    if r.provider is None:
        st.info("The content assessment is not part of this report, so the dashboard shows delivery, "
                "slide and alignment results only.")

    columns = st.columns(5)
    m = r.metrics
    kpi(columns[0], "Speaking pace", f"{m.wpm:.0f} WPM" if m else "n/a",
        pace_badge(m.wpm) if m else "")
    kpi(columns[1], "Filler words", str(len(m.fillers)) if m else "n/a",
        f":gray[{m.fillers_per_minute}/min]" if m and m.fillers else ":gray[none detected]" if m else "")
    kpi(columns[2], "Long pauses", str(len(m.pauses)) if m else "n/a",
        f":gray[{m.mid_phrase_pause_count} mid-phrase]" if m else "")
    flagged = count_flagged(r, "dense_text", "small_text")
    kpi(columns[3], "Slides flagged", f"{flagged} of {len(r.deck.slides)}",
        badge("Check slides", "orange") if flagged else badge("None flagged", "green"))
    strengths = sum(1 for f in r.findings if f.kind == "strength")
    improvements = len(r.findings) - strengths
    kpi(columns[4], "Content findings", f"{strengths} + {improvements}" if r.provider else "off",
        ":gray[strengths + improvements]" if r.provider else "")

    left, right = st.columns(2)
    with left:
        st.subheader("What went well")
        if r.strengths:
            for f in r.strengths:
                finding_card(f)
        else:
            st.caption("No strengths identified with supporting evidence." if r.provider
                       else "Not available without the content assessment.")
    with right:
        st.subheader("Improve first")
        if r.priorities:
            for f in r.priorities:
                finding_card(f)
        else:
            st.caption("No improvements identified with supporting evidence." if r.provider
                       else "Not available without the content assessment.")
    st.caption("Open the other sections above for the details behind each number.")


def pace_chart(r: Report) -> alt.Chart:
    low, high = WPM_REFERENCE_RANGE
    windows = r.metrics.window_wpm
    top = max(high, max(w.wpm for w in windows)) * 1.15
    scale = alt.Scale(domain=[0, top])
    df = pd.DataFrame({"Window": [f"{fmt_time(w.start)}-{fmt_time(w.end)}" for w in windows],
                       "Words per minute": [w.wpm for w in windows]})
    bars = alt.Chart(df).mark_bar().encode(
        x=alt.X("Window:N", sort=None, title=None),
        y=alt.Y("Words per minute:Q", scale=scale), tooltip=["Window", "Words per minute"])
    band = alt.Chart(pd.DataFrame({"low": [low], "high": [high]})).mark_rect(
        opacity=0.12, color="#2e9e5b").encode(y=alt.Y("low:Q", scale=scale), y2="high:Q")
    return band + bars


def events_chart(r: Report) -> alt.Chart | None:
    rows = [{"Type": "Pause (natural)" if p.after_punctuation else "Pause (mid-phrase)",
             "start": p.start, "end": p.end} for p in r.metrics.pauses]
    rows += [{"Type": "Filler word", "start": f.start, "end": f.start + 0.5} for f in r.metrics.fillers]
    if not rows:
        return None
    return alt.Chart(pd.DataFrame(rows)).mark_bar(height=18).encode(
        x=alt.X("start:Q", title="Seconds", scale=alt.Scale(domain=[0, max(r.duration_seconds, 1)])),
        x2="end:Q", y=alt.Y("Type:N", title=None), color=alt.Color("Type:N", legend=None),
        tooltip=["Type", "start", "end"])


def render_speech(r: Report) -> None:
    m = r.metrics
    if not m:
        st.info("Delivery metrics are unavailable for this recording.")
        return
    columns = st.columns(4)
    kpi(columns[0], "Speaking pace", f"{m.wpm:.0f} WPM", pace_badge(m.wpm))
    kpi(columns[1], "Filler words", str(len(m.fillers)), f":gray[{m.fillers_per_minute} per minute]")
    kpi(columns[2], "Long pauses", str(len(m.pauses)), f":gray[{m.mid_phrase_pause_count} mid-phrase]")
    kpi(columns[3], "Longest pause", f"{m.longest_pause_seconds:.1f} s", f":gray[{m.total_pause_seconds:.1f} s in total]")

    if m.window_wpm:
        st.subheader("Pace over time")
        st.altair_chart(pace_chart(r))
        low, high = WPM_REFERENCE_RANGE
        st.caption(f"Bars show words per minute in 30-second windows. The green band marks {low}-{high}, "
                   "a rule-of-thumb range, not a standard.")
    chart = events_chart(r)
    if chart is not None:
        st.subheader("Pauses and filler words")
        st.altair_chart(chart)
    else:
        st.caption("No long pauses or filler words were detected.")

    st.subheader("What the numbers mean")
    for note in r.delivery_notes:
        with st.container(border=True):
            st.markdown(f"**{note.label}** · {note.value}")
            if note.note:
                st.caption(note.note)
    with st.expander("Every filler word"):
        if m.fillers:
            st.dataframe(pd.DataFrame([{"Time": fmt_time(f.start), "Word": f.text, "Segment": f.segment_id}
                                       for f in m.fillers]), hide_index=True)
        else:
            st.caption("None detected. Speech recognition often omits “um” and “uh”.")
    with st.expander("Every long pause"):
        if m.pauses:
            st.dataframe(pd.DataFrame([{"Time": f"{fmt_time(p.start)}-{fmt_time(p.end)}",
                                        "Length (s)": p.duration,
                                        "Type": "after punctuation" if p.after_punctuation else "mid-phrase",
                                        "Segment": p.segment_id} for p in m.pauses]), hide_index=True)
        else:
            st.caption("None.")


def criterion_status(r: Report, criterion: str) -> str:
    kinds = {f.kind for f in r.findings if f.criterion == criterion}
    if "improvement" in kinds:
        return ":orange[⚠ Improve]"
    if "strength" in kinds:
        return ":green[✓ Strong]"
    if any(f.criterion == criterion for f in r.not_assessed):
        return ":gray[– Not assessed]"
    return ":gray[—]"


def render_explanation(r: Report) -> None:
    if not r.findings and not r.not_assessed:
        st.info("There are no content findings in this report. Run the analysis with the content "
                "assessment switched on to get them.")
        return
    st.caption(f"Assessed by {r.provider}. Code verifies that each quote, time and slide exists; the "
               "judgments themselves are the model's opinion.")
    for column, criterion in zip(st.columns(6), CRITERIA_ORDER):
        with column.container(border=True):
            st.caption(SHORT_CRITERIA[criterion])
            st.markdown(criterion_status(r, criterion))
    for criterion in CRITERIA_ORDER:
        items = [f for f in r.findings if f.criterion == criterion]
        missing = [f for f in r.not_assessed if f.criterion == criterion]
        if not items and not missing:
            continue
        st.subheader(CRITERION_LABELS[criterion])
        for f in items:
            finding_card(f, show_criterion=False)
        for f in missing:
            st.caption(f"Not assessed: {safe(f.observation)}")
    if r.rejected_count:
        st.caption(f"{r.rejected_count} model finding(s) were discarded because their evidence "
                   "could not be verified.")


def alignment_message(r: Report) -> str:
    a = r.alignment
    if a.matched_segment_ratio < 0.2:
        return "Almost nothing you said matches the slides. Check that these slides belong to this recording."
    text = f"{a.matched_segment_ratio:.0%} of your speech relates to a specific slide."
    if a.reading_ratio is not None and a.reading_ratio >= 0.5:
        text += " A large share closely follows the slide wording, which can mean reading from the slides."
    if a.order_consistency is not None and a.order_consistency < 0.7:
        text += " The matched slide order jumps around, so treat the matches with caution."
    return text


def render_alignment(r: Report) -> None:
    a = r.alignment
    if not a:
        return
    with st.container(border=True):
        st.markdown(f"**Speech vs slides** {badge('experimental', 'violet')}")
        st.markdown(alignment_message(r))
        columns = st.columns(3)
        columns[0].metric("Speech matched to a slide", f"{a.matched_segment_ratio:.0%}")
        columns[1].metric("Following slide wording",
                          f"{a.reading_ratio:.0%}" if a.reading_ratio is not None else "n/a")
        columns[2].metric("Slide order consistency",
                          f"{a.order_consistency:.0%}" if a.order_consistency is not None else "n/a")
        times = {s.id: s.start for s in r.transcript.segments}
        matched = [{"Time (s)": times[x.segment_id], "Slide": x.slide_number}
                   for x in a.segments if x.slide_number is not None]
        if matched:
            st.caption("Which slide your speech relates to, over time:")
            st.altair_chart(alt.Chart(pd.DataFrame(matched)).mark_line(point=True).encode(
                x=alt.X("Time (s):Q"),
                y=alt.Y("Slide:Q", scale=alt.Scale(domain=[0, len(r.deck.slides) + 1]),
                        axis=alt.Axis(tickMinStep=1)),
                tooltip=["Time (s)", "Slide"]))
        st.caption("Slides never matched: " + (", ".join(map(str, a.unmatched_slides)) or "none"))
        if st.toggle("Show details for each segment", key="alignment_details"):
            st.dataframe(pd.DataFrame([{
                "Time": fmt_time(times.get(x.segment_id)), "Segment": x.segment_id,
                "Slide": x.slide_number if x.slide_number is not None else "-",
                "Word overlap": x.overlap_score, "Same-order ratio": x.sequence_ratio,
                "Follows slide wording": "yes" if x.reads_slide else "no"} for x in a.segments]),
                hide_index=True)


def render_slides(r: Report) -> None:
    columns = st.columns(4)
    kpi(columns[0], "Slides", str(len(r.deck.slides)))
    kpi(columns[1], "Dense text", str(count_flagged(r, "dense_text")), ":gray[more than 80 words]")
    kpi(columns[2], "Small text", str(count_flagged(r, "small_text")), ":gray[body font under 14 pt]")
    kpi(columns[3], "Image-only", str(count_flagged(r, "ocr_text", "no_extractable_text")),
        ":gray[read with OCR or no text]")
    st.caption("Flags are screening signals. A table or a labelled diagram can look “dense” without being "
               "hard to read, so check the slide before changing it.")
    render_alignment(r)

    st.subheader("Slide by slide")
    for start in range(0, len(r.deck.slides), 3):
        for column, s in zip(st.columns(3), r.deck.slides[start:start + 3]):
            with column.container(border=True):
                if s.image_path and Path(s.image_path).exists():
                    st.image(s.image_path)
                else:
                    st.caption("No rendered image available.")
                tags = " ".join(badge(*FLAG_BADGES[f]) for f in s.flags if f in FLAG_BADGES)
                st.markdown(f"**Slide {s.slide_number}** {tags}")
                font = f"{s.body_font_pt} pt" if s.body_font_pt else "font n/a"
                st.caption(f"{s.word_count} words · {font} · text covers {s.text_area_ratio:.0%}")
                with st.expander("Extracted text"):
                    st.text(s.text or "(none)")


def render_transcript(r: Report) -> None:
    st.caption("Automatic transcription, so it can contain errors. 📌 marks a sentence used as evidence "
               "in a finding.")
    query = st.text_input("Search the transcript", placeholder="Type a word or phrase")
    cited = {sid for f in r.findings + r.not_assessed for sid in f.evidence.segment_ids}
    shown = [s for s in r.transcript.segments if query.lower() in s.text.lower()]
    st.caption(f"Showing {len(shown)} of {len(r.transcript.segments)} segments")
    for s in shown:
        pin = "📌 " if s.id in cited else ""
        st.markdown(f"`{fmt_time(s.start)}` {pin}{safe(s.text)}")


def render_reliability(r: Report) -> None:
    st.subheader("How to read this report")
    st.markdown(
        "- **Measured by code:** pace, filler words, pauses, slide text and the speech-to-slide matching.\n"
        "- **Judged by a model:** the content findings. Code checks that their evidence exists, not that "
        "the judgment is right.\n"
        "- **No overall score:** the criteria are not yet validated against human reviewers.\n"
        "- **Confidence** is lowered automatically when a finding rests on too little evidence.")
    st.subheader("Limitations of this report")
    for limitation in r.limitations:
        st.markdown(f"- {limitation}")
    if r.warnings:
        st.subheader("Warnings")
        for warning in r.warnings:
            st.markdown(f"- {warning}")
    if r.timings:
        st.caption("Processing time (seconds): " + ", ".join(f"{k} {v}" for k, v in r.timings.items()))


SECTIONS = {NAV[0]: render_summary, NAV[1]: render_speech, NAV[2]: render_explanation,
            NAV[3]: render_slides, NAV[4]: render_transcript, NAV[5]: render_reliability}


def render_dashboard(r: Report) -> None:
    render_header(r)
    choice = st.segmented_control("Report sections", NAV, default=NAV[0], key="nav",
                                  label_visibility="collapsed")
    SECTIONS[choice or NAV[0]](r)   # choice is None if the user deselects the active section


def main() -> None:
    st.set_page_config(page_title="Presentation Skills Assessment", page_icon="🎤", layout="wide",
                       initial_sidebar_state="collapsed")
    report = st.session_state.get("report")
    if report is None:
        render_landing()
    else:
        render_dashboard(report)


main()
