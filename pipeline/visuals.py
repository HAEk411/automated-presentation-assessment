"""Dashboard charts (Altair). Pure functions: a Report goes in, a chart or None comes out.

Colours are chosen for a dark background. Each function returns None when there is nothing
to draw, so the UI can skip the card instead of showing an empty chart.
"""
import altair as alt
import pandas as pd

from config import DENSE_WORD_THRESHOLD, SMALL_FONT_PT
from pipeline.report import WPM_REFERENCE_RANGE, fmt_time
from schemas.report import Report

GREEN, AMBER, ORANGE, RED = "#34D399", "#FBBF24", "#FB923C", "#F87171"
BLUE, VIOLET, GRAY = "#60A5FA", "#A78BFA", "#94A3B8"

CRITERIA = ["opening", "structure", "coherence", "explanation", "examples_evidence", "conclusion"]
SHORT_CRITERIA = {"opening": "Opening", "structure": "Structure", "coherence": "Coherence",
                  "explanation": "Explanation", "examples_evidence": "Examples", "conclusion": "Conclusion"}


def _category_scale(pairs: dict[str, str]) -> alt.Scale:
    return alt.Scale(domain=list(pairs), range=list(pairs.values()))


def pace_bullet(wpm: float) -> alt.Chart:
    """Bullet chart: the speaker's pace against slower / typical / faster bands."""
    low, high = WPM_REFERENCE_RANGE
    top = max(220, int(wpm * 1.15 / 10 + 1) * 10)
    x_scale = alt.Scale(domain=[0, top])
    bands = pd.DataFrame({"Band": ["Slower", "Typical", "Faster"], "start": [0, low, high],
                          "end": [low, high, top], "row": "pace"})
    value = pd.DataFrame({"start": [0], "WPM": [wpm], "row": "pace"})
    y = alt.Y("row:N", axis=None)
    band_layer = alt.Chart(bands).mark_bar(size=36, opacity=0.28).encode(
        x=alt.X("start:Q", scale=x_scale, title="Words per minute"), x2="end:Q", y=y,
        color=alt.Color("Band:N", legend=None, scale=_category_scale(
            {"Slower": AMBER, "Typical": GREEN, "Faster": AMBER})),
        tooltip=["Band", "start", "end"])
    bar_layer = alt.Chart(value).mark_bar(size=12, color=BLUE).encode(
        x=alt.X("start:Q", scale=x_scale), x2="WPM:Q", y=y, tooltip=["WPM"])
    tick_layer = alt.Chart(value).mark_tick(size=44, thickness=3, color="#F8FAFC").encode(
        x=alt.X("WPM:Q", scale=x_scale), y=y)
    return (band_layer + bar_layer + tick_layer).properties(height=90)


def pace_over_time(r: Report) -> alt.Chart | None:
    windows = r.metrics.window_wpm if r.metrics else []
    if not windows:
        return None
    low, high = WPM_REFERENCE_RANGE
    top = max(high, max(w.wpm for w in windows)) * 1.2
    y_scale = alt.Scale(domain=[0, top])
    df = pd.DataFrame({"Seconds": [round((w.start + w.end) / 2, 1) for w in windows],
                       "Window": [f"{fmt_time(w.start)}-{fmt_time(w.end)}" for w in windows],
                       "Words per minute": [w.wpm for w in windows]})
    band = alt.Chart(pd.DataFrame({"low": [low], "high": [high]})).mark_rect(
        opacity=0.12, color=GREEN).encode(y=alt.Y("low:Q", scale=y_scale, title="Words per minute"), y2="high:Q")
    line = alt.Chart(df).mark_area(line={"color": BLUE}, color=BLUE, opacity=0.22,
                                   interpolate="monotone", point={"color": BLUE, "size": 70}).encode(
        x=alt.X("Seconds:Q", title="Seconds"), y=alt.Y("Words per minute:Q", scale=y_scale, title="Words per minute"),
        tooltip=["Window", "Words per minute"])
    return (band + line).properties(height=240)


def events_timeline(r: Report) -> alt.Chart | None:
    if not r.metrics:
        return None
    rows = [{"Event": "Pause, natural" if p.after_punctuation else "Pause, mid-phrase",
             "start": p.start, "end": p.end} for p in r.metrics.pauses]
    rows += [{"Event": "Filler word", "start": f.start, "end": f.start + 0.5} for f in r.metrics.fillers]
    if not rows:
        return None
    return alt.Chart(pd.DataFrame(rows)).mark_bar(height=16, cornerRadius=3).encode(
        x=alt.X("start:Q", title="Seconds", scale=alt.Scale(domain=[0, max(r.duration_seconds, 1)])),
        x2="end:Q",
        y=alt.Y("Event:N", title=None, sort=["Filler word", "Pause, mid-phrase", "Pause, natural"]),
        color=alt.Color("Event:N", legend=None, scale=_category_scale(
            {"Pause, natural": GRAY, "Pause, mid-phrase": AMBER, "Filler word": RED})),
        tooltip=["Event", "start", "end"]).properties(height=130)


def pause_histogram(r: Report) -> alt.Chart | None:
    if not r.metrics or not r.metrics.pauses:
        return None
    df = pd.DataFrame({"Pause length (s)": [p.duration for p in r.metrics.pauses]})
    return alt.Chart(df).mark_bar(color=AMBER, cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
        x=alt.X("Pause length (s):Q", bin=alt.Bin(step=0.5), title="Pause length (seconds)"),
        y=alt.Y("count():Q", title="Pauses", axis=alt.Axis(tickMinStep=1))).properties(height=240)


def fillers_by_word(r: Report) -> alt.Chart | None:
    if not r.metrics or not r.metrics.fillers:
        return None
    counts: dict[str, int] = {}
    for f in r.metrics.fillers:
        counts[f.text] = counts.get(f.text, 0) + 1
    df = pd.DataFrame({"Word": list(counts), "Count": list(counts.values())})
    return alt.Chart(df).mark_bar(color=RED, cornerRadiusEnd=3).encode(
        x=alt.X("Count:Q", axis=alt.Axis(tickMinStep=1),
                scale=alt.Scale(domain=[0, max(3, max(counts.values()) + 1)])),
        y=alt.Y("Word:N", sort="-x", title=None),
        tooltip=["Word", "Count"]).properties(height=max(60, 34 * len(counts)))


def findings_by_criterion(r: Report) -> alt.Chart | None:
    if not r.findings:
        return None
    rows = []
    for criterion in CRITERIA:
        for kind, label in (("strength", "Strength"), ("improvement", "Improvement")):
            rows.append({"Criterion": SHORT_CRITERIA[criterion], "Type": label,
                         "Findings": sum(1 for f in r.findings if f.criterion == criterion and f.kind == kind)})
    most = max(sum(1 for f in r.findings if f.criterion == c) for c in CRITERIA)
    return alt.Chart(pd.DataFrame(rows)).mark_bar(cornerRadiusEnd=3).encode(
        x=alt.X("sum(Findings):Q", title="Findings", axis=alt.Axis(tickMinStep=1),
                scale=alt.Scale(domain=[0, max(3, most + 1)])),
        y=alt.Y("Criterion:N", sort=[SHORT_CRITERIA[c] for c in CRITERIA], title=None),
        color=alt.Color("Type:N", legend=alt.Legend(orient="bottom", title=None),
                        scale=_category_scale({"Strength": GREEN, "Improvement": AMBER})),
        tooltip=["Criterion", "Type", "Findings"]).properties(height=220)


def slide_health_donut(r: Report) -> alt.Chart | None:
    slides = r.deck.slides
    if not slides:
        return None
    def category(flags: list[str]) -> str:
        if "ocr_text" in flags or "no_extractable_text" in flags:
            return "Image-only"
        if "dense_text" in flags:
            return "Dense text"
        if "small_text" in flags:
            return "Small text"
        return "No issues"
    order = {"No issues": GREEN, "Dense text": AMBER, "Small text": ORANGE, "Image-only": BLUE}
    counts = {name: 0 for name in order}
    for s in slides:
        counts[category(s.flags)] += 1
    df = pd.DataFrame({"Category": list(counts), "Slides": list(counts.values())})
    df = df[df["Slides"] > 0]
    donut = alt.Chart(df).mark_arc(innerRadius=62, outerRadius=92, cornerRadius=3).encode(
        theta=alt.Theta("Slides:Q", stack=True),
        color=alt.Color("Category:N", scale=_category_scale(order),
                        legend=alt.Legend(orient="bottom", title=None)),
        tooltip=["Category", "Slides"])
    center = alt.Chart(pd.DataFrame({"t": [str(len(slides))]})).mark_text(
        fontSize=30, fontWeight=600, color="#F8FAFC").encode(text="t:N")
    return (donut + center).properties(height=230)


def words_per_slide(r: Report) -> alt.Chart | None:
    if not r.deck.slides:
        return None
    df = pd.DataFrame({"Slide": [s.slide_number for s in r.deck.slides],
                       "Words": [s.word_count for s in r.deck.slides]})
    df["Status"] = ["Dense" if w > DENSE_WORD_THRESHOLD else "OK" for w in df["Words"]]
    bars = alt.Chart(df).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
        x=alt.X("Slide:O", title="Slide", axis=alt.Axis(labelAngle=0)), y=alt.Y("Words:Q", title="Words"),
        color=alt.Color("Status:N", legend=None, scale=_category_scale({"OK": BLUE, "Dense": AMBER})),
        tooltip=["Slide", "Words"])
    rule = alt.Chart(pd.DataFrame({"y": [DENSE_WORD_THRESHOLD]})).mark_rule(
        color=AMBER, strokeDash=[5, 4]).encode(y=alt.Y("y:Q", title="Words"))
    return (bars + rule).properties(height=220)


def font_per_slide(r: Report) -> alt.Chart | None:
    rows = [{"Slide": s.slide_number, "Body font (pt)": s.body_font_pt}
            for s in r.deck.slides if s.body_font_pt]
    if not rows:
        return None
    df = pd.DataFrame(rows)
    df["Status"] = ["Small" if f < SMALL_FONT_PT else "OK" for f in df["Body font (pt)"]]
    bars = alt.Chart(df).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
        x=alt.X("Slide:O", title="Slide", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Body font (pt):Q", title="Body font (pt)"),
        color=alt.Color("Status:N", legend=None, scale=_category_scale({"OK": BLUE, "Small": ORANGE})),
        tooltip=["Slide", "Body font (pt)"])
    rule = alt.Chart(pd.DataFrame({"y": [SMALL_FONT_PT]})).mark_rule(
        color=ORANGE, strokeDash=[5, 4]).encode(y=alt.Y("y:Q", title="Body font (pt)"))
    return (bars + rule).properties(height=220)


def slide_timeline(r: Report) -> alt.Chart | None:
    """Gantt chart: which slide the speech related to, and when."""
    if not r.alignment:
        return None
    times = {s.id: (s.start, s.end) for s in r.transcript.segments}
    rows = [{"Slide": f"Slide {a.slide_number}", "order": a.slide_number,
             "start": times[a.segment_id][0], "end": times[a.segment_id][1],
             "Speech": "Follows slide wording" if a.reads_slide else "In own words"}
            for a in r.alignment.segments if a.slide_number is not None]
    if not rows:
        return None
    df = pd.DataFrame(rows)
    labels = [f"Slide {n}" for n in sorted(df["order"].unique())]
    return alt.Chart(df).mark_bar(height=16, cornerRadius=3).encode(
        x=alt.X("start:Q", title="Seconds", scale=alt.Scale(domain=[0, max(r.duration_seconds, 1)])),
        x2="end:Q", y=alt.Y("Slide:N", sort=labels, title=None),
        color=alt.Color("Speech:N", legend=alt.Legend(orient="bottom", title=None),
                        scale=_category_scale({"In own words": BLUE, "Follows slide wording": VIOLET})),
        tooltip=["Slide", "Speech", "start", "end"]).properties(height=max(110, 26 * len(labels) + 50))
