import re
import sys
from pathlib import Path

from config import DISFLUENCY_PROMPT, TEMP_DIR
from pipeline.transcription import transcribe

audio = Path(sys.argv[1])
prompt = DISFLUENCY_PROMPT if "--prompt" in sys.argv else None

t = transcribe(audio, prompt=prompt)
print(f"Prompt used: {bool(prompt)}")
print(f"Duration: {t.duration:.1f}s | words: {len(t.words)} | segments: {len(t.segments)}")
print(f"Warnings: {t.warnings}")
print("\nFirst 5 words:")
for w in t.words[:5]:
    print(f"  {w.start:6.2f}-{w.end:6.2f}  {w.text}")

tokens = [re.sub(r"[^a-z]", "", w.text.lower()) for w in t.words]
fillers = [x for x in tokens if x in {"um", "umm", "uh", "uhh", "er", "hmm", "erm"}]
print(f"\nFiller tokens found (um/uh/er/hmm): {len(fillers)}")
print(f"\nTranscript:\n{t.text}")

out = TEMP_DIR / "transcript.json"
out.write_text(t.model_dump_json(indent=2), encoding="utf-8")
print(f"\nSaved {out}")