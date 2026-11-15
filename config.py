import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent
TEMP_DIR = BASE_DIR / "temp"
TEMP_DIR.mkdir(exist_ok=True)

SUPPORTED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
AUDIO_SAMPLE_RATE = 16000

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
WHISPER_MODEL = "whisper-large-v3-turbo"
MAX_UPLOAD_MB = 25  # Groq free-tier file limit
DISFLUENCY_PROMPT = "Umm, uh, so, you know, like, I mean, hmm, er."
PAUSE_THRESHOLD_SECONDS = 0.7
WINDOW_SECONDS = 30
FILLER_WORDS = {"um", "umm", "uh", "uhh", "er", "erm", "hmm", "ah"}
FILLER_PHRASES = [("you", "know"), ("i", "mean")]
AMBIGUOUS_WORDS = {"like", "so", "basically", "actually", "literally"}

MAX_SLIDES = 60
RENDER_DPI = 100
REFERENCE_SLIDE_HEIGHT_PT = 540   # a 16:9 slide is 960x540 pt
DENSE_WORD_THRESHOLD = 80         # words per slide
SMALL_FONT_PT = 14               # body text below this (at reference size) is flagged

LLM_MODEL = "openai/gpt-oss-120b"
LLM_MAX_TOKENS = 8000          # reasoning models spend tokens thinking before the JSON
LLM_REASONING_EFFORT = "medium"  # "low" is faster and cheaper 
LLM_MAX_RETRIES = 1
SLIDE_PROMPT_CHARS = 400  # per-slide text sent to the LLM