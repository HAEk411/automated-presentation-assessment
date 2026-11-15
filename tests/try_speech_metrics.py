from config import TEMP_DIR
from schemas.speech import Transcript
from pipeline.speech_metrics import compute_speech_metrics

t = Transcript.model_validate_json((TEMP_DIR / "transcript.json").read_text(encoding="utf-8"))
m = compute_speech_metrics(t)
print(m.model_dump_json(indent=2))
print("words in list vs text.split():", len(t.words), len(t.text.split()))