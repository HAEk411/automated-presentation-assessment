"""Command-line run of the whole pipeline (real Groq calls). Usage:
    uv run python -m tests.try_pipeline path/to/video.mp4 path/to/slides.pdf [--mock]
"""
import sys
from pathlib import Path

from config import TEMP_DIR
from pipeline.assessment import MockProvider
from pipeline.export import report_to_markdown
from pipeline.groq_provider import GroqProvider
from pipeline.orchestrator import run_pipeline

video, slides = Path(sys.argv[1]), Path(sys.argv[2])
provider = MockProvider() if "--mock" in sys.argv else GroqProvider()


def progress(stage, fraction, message):
    print(f"[{fraction:4.0%}] {message}")


report = run_pipeline(video, slides, TEMP_DIR / "cli_run", provider, progress)
out_dir = Path("outputs")
out_dir.mkdir(exist_ok=True)
(out_dir / "report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")
(out_dir / "report.md").write_text(report_to_markdown(report), encoding="utf-8")
print(f"\nProvider: {report.provider} | findings: {len(report.findings)} | "
      f"rejected: {report.rejected_count} | warnings: {len(report.warnings)}")
print(f"Timings (s): {report.timings}")
print("Saved outputs/report.json and outputs/report.md")
