# Automated Presentation Assessment

A Streamlit app that analyzes an English presentation video alongside its slides and produces an evidence-backed report on delivery, explanation, and slide design.

> **Proof of concept:** the workflow is implemented, but the assessment has not been validated against human reviewers. Treat the findings as feedback to review, not as a grade.

## What you get

Upload a video and its slides (PDF or PPTX). The report has six sections:

| Section | Includes |
|---|---|
| **Summary** | Main delivery indicators, slide flags, strengths, and suggested improvements |
| **Speech** | Speaking pace, pauses, and detected filler words |
| **Explanation** | Feedback on six content criteria, with transcript quotes and timestamps |
| **Slides** | Per-slide text and layout checks, plus experimental speech-to-slide matching |
| **Transcript** | Searchable transcript with cited segments marked |
| **Reliability** | Warnings, processing details, and limitations |

There is no overall score: the rubric and thresholds have not been validated.

## How it works

```mermaid
flowchart TD
    V["Video"] --> F["FFmpeg: extract audio"]
    F --> W["Groq Whisper: transcription"]
    S["PDF / PPTX"] --> P["Local slide extraction<br/>PyMuPDF / python-pptx"]
    P --> O["OCR for image-only slides<br/>(when available)"]
    W --> M["Speech metrics"]
    W --> A["Experimental speech-to-slide matching"]
    P --> A
    W --> L["Groq LLM assessment<br/>(optional)"]
    P --> L
    L --> E["Evidence validation"]
    M --> R["Report"]
    A --> R
    E --> R
    R --> U["Streamlit dashboard<br/>Markdown / JSON export"]
```

Slides are processed locally before transcription. The app then extracts audio and sends it to Groq Whisper. Speech metrics and slide matching are calculated in the pipeline. When content assessment is enabled, the transcript and shortened slide text are sent to a Groq LLM. Code checks that cited transcript segments, quotes, and slide references exist before findings are added to the report.

Evidence validation checks that the evidence exists; it does not verify that the model's judgment is correct.

## Setup

### Requirements

- Python **3.13+**
- [uv](https://docs.astral.sh/uv/)
- [FFmpeg](https://ffmpeg.org/) (`ffmpeg` and `ffprobe` must be on `PATH`)
- A [Groq API key](https://console.groq.com/)
- [LibreOffice](https://www.libreoffice.org/) (optional; used to render PPTX slides for layout analysis)

Install FFmpeg:

```bash
# Windows
winget install Gyan.FFmpeg

# macOS
brew install ffmpeg

# Debian / Ubuntu
sudo apt install ffmpeg
```

Clone and install:

```bash
git clone https://github.com/HAEk411/automated-presentation-assessment.git
cd automated-presentation-assessment
uv sync
```

Create `.env` in the project root:

```dotenv
GROQ_API_KEY=your_groq_api_key_here
```

Keep this key private; do not commit `.env`.

OCR dependencies are included in the project. Image-only slides are read with RapidOCR when it is available.

## Run

```bash
uv run streamlit run app.py
```

Upload the video and matching slides, choose whether to include the content assessment, then select **Analyze presentation**. You can download the report as Markdown or JSON. A previously saved JSON report can be opened without rerunning the analysis.

**Transcription always uses Groq.** A Groq API key is required for every new analysis, even when content assessment is turned off.

## Supported inputs

| Input | Formats | Limit |
|---|---|---:|
| Video | MP4, MOV, MKV, WEBM, AVI | 500 MB, 10 minutes |
| Slides | PDF, PPTX | 50 MB, 60 slides |

English only.

For PPTX files, LibreOffice is used to render slides when installed. Without it, the app extracts text only; slide images, font sizes, and layout checks are unavailable.

## Tests

The tests are standalone Python scripts with assertions (not pytest tests). Run them from the project root:

```bash
uv run python -m tests.test_evidence
uv run python -m tests.test_speech_metrics
uv run python -m tests.test_slides
uv run python -m tests.test_alignment
uv run python -m tests.test_report
uv run python -m tests.test_limits
uv run python -m tests.test_ocr
uv run python -m tests.test_visuals
uv run python -m tests.test_pipeline_offline
uv run python -m tests.test_ui
```

The offline pipeline and UI tests use mock providers instead of making Groq assessment calls. The pipeline test still requires FFmpeg for its media-processing checks. Manual `tests/try_*` scripts may make real API requests.

## Data handling

- Video and slide files are processed in a temporary local directory; the original files are not sent to Groq.
- Extracted audio is sent to Groq Whisper and deleted after the transcription attempt.
- When content assessment is enabled, the transcript and shortened slide text are sent to the Groq LLM.
- Temporary uploaded video and slide files are deleted after processing. Rendered slide images may remain in the run directory until the next analysis clears it.
- JSON exports include the transcript and extracted slide data.

Do not use confidential recordings or slides without checking the service's current terms and privacy policy.

## Limitations

- Speech recognition errors can affect the transcript, pause timings, filler counts, and content feedback. Fillers omitted by Whisper cannot be counted.
- Speaking-rate and slide-design thresholds are heuristics, not validated standards.
- Slide text inside charts and images may not be extracted. OCR can make mistakes.
- Speech-to-slide matching is experimental text overlap; it cannot determine whether a speaker is reading from a slide.
- The LLM's feedback is subjective. Evidence checks validate references and quotes, not the correctness of the feedback.
- Confidence adjustments are rule-based, not statistical.
- The app does not assess gestures, eye contact, posture, or other non-verbal delivery.

## License

No license is currently specified. Add a `LICENSE` file before allowing reuse under explicit terms.
