from config import TEMP_DIR
from pipeline.assessment import run_assessment
from pipeline.groq_provider import GroqProvider
from schemas.slides import SlideDeck
from schemas.speech import Transcript

t = Transcript.model_validate_json((TEMP_DIR / "transcript.json").read_text(encoding="utf-8"))
d = SlideDeck.model_validate_json((TEMP_DIR / "slides.json").read_text(encoding="utf-8"))
result = run_assessment(t, d, GroqProvider())

print(f"Provider: {result.provider} | verified: {len(result.findings)} | rejected: {len(result.rejected)}\n")
for f in result.findings:
    span = f"{f.start:.0f}-{f.end:.0f}s" if f.start is not None else "n/a"
    print(f"[{f.criterion}] {f.kind} ({span}, {f.confidence}): {f.observation}")
    if f.evidence.quote:
        print(f"    quote: {f.evidence.quote!r}")
    if f.recommendation:
        print(f"    do: {f.recommendation}")
print("\nREJECTED:")
for r in result.rejected:
    print(f"  [{r.finding.criterion}] {r.reasons}")
(TEMP_DIR / "assessment.json").write_text(result.model_dump_json(indent=2), encoding="utf-8")