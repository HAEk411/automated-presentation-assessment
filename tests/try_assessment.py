from config import TEMP_DIR
from pipeline.assessment import MockProvider, run_assessment
from schemas.slides import SlideDeck
from schemas.speech import Transcript

t = Transcript.model_validate_json((TEMP_DIR / "transcript.json").read_text(encoding="utf-8"))
d = SlideDeck.model_validate_json((TEMP_DIR / "slides.json").read_text(encoding="utf-8"))
result = run_assessment(t, d, MockProvider())

print(f"Provider: {result.provider} | verified: {len(result.findings)} | rejected: {len(result.rejected)}\n")
for f in result.findings:
    span = f"{f.start:.1f}-{f.end:.1f}s" if f.start is not None else "n/a"
    print(f"[{f.criterion}] {f.kind} ({span}): {f.observation}")
    print(f"    quote: {f.evidence.quote!r}")