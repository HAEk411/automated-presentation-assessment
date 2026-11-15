import json

from groq import Groq, GroqError
from pydantic import ValidationError

from config import (GROQ_API_KEY, LLM_MAX_RETRIES, LLM_MAX_TOKENS, LLM_MODEL, LLM_REASONING_EFFORT, SLIDE_PROMPT_CHARS)
from pipeline.assessment import AssessmentError
from schemas.assessment import LLMAssessment
from schemas.slides import SlideDeck
from schemas.speech import Transcript

SYSTEM_PROMPT = """You are assessing an English presentation using a fixed rubric.
Use ONLY the transcript segments and slide text provided. Do not infer audience reactions,
speaker personality, confidence, or intent. Separate observation from recommendation.

Rubric criteria (use these exact names):
opening, structure, coherence, explanation, examples_evidence, conclusion

Rules:
- Return at least one finding per criterion, at most two.
- kind is "strength", "improvement", or "insufficient_evidence".
- For strength and improvement: cite segment_ids from the transcript and copy "quote"
  VERBATIM from those segments (max 25 words; use "..." to skip words inside a quote).
- slide_numbers is optional: use it only when slide text supports the finding.
- An improvement needs a concrete, actionable recommendation.
- If the evidence is not enough, use kind "insufficient_evidence" with no quote. Do not invent problems.
- confidence is "low", "medium", or "high". The transcript may contain speech-recognition errors.

Return ONLY a JSON object in exactly this shape:
{"findings": [{"criterion": "opening", "kind": "strength",
  "observation": "...", "evidence": {"quote": "...", "segment_ids": ["seg_0"], "slide_numbers": []},
  "recommendation": "", "confidence": "medium"}]}"""


def build_prompt(transcript: Transcript, deck: SlideDeck | None) -> str:
    lines = ["TRANSCRIPT SEGMENTS:"]
    lines += [f"[{s.id}] ({s.start:.0f}s-{s.end:.0f}s) {s.text}" for s in transcript.segments]
    if deck:
        lines += ["", "SLIDES:"]
        for s in deck.slides:
            text = " ".join(s.text.split())[:SLIDE_PROMPT_CHARS]
            lines.append(f"[slide {s.slide_number}] {text}")
    return "\n".join(lines)


class GroqProvider:
    def __init__(self):
        if not GROQ_API_KEY:
            raise AssessmentError("GROQ_API_KEY is missing. Add it to your .env file.")
        self.client = Groq(api_key=GROQ_API_KEY)
        self.name = f"groq:{LLM_MODEL}"

    def assess(self, transcript: Transcript, deck: SlideDeck | None) -> LLMAssessment:
        messages = [{"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": build_prompt(transcript, deck)}]
        last_error = None
        for _ in range(LLM_MAX_RETRIES + 1):
            try:
                response = self.client.chat.completions.create(     # <- this is the call
                    model=LLM_MODEL, messages=messages, temperature=0.0,
                    response_format={"type": "json_object"},
                    max_completion_tokens=LLM_MAX_TOKENS,
                    reasoning_effort=LLM_REASONING_EFFORT)
            except GroqError as e:
                raise AssessmentError(f"Groq request failed: {e}")
            content = response.choices[0].message.content or ""
            try:
                return LLMAssessment.model_validate(json.loads(content))
            except (json.JSONDecodeError, ValidationError) as e:
                last_error = e
                messages += [
                    {"role": "assistant", "content": content},
                    {"role": "user", "content": f"That JSON was invalid: {str(e)[:500]}. "
                                                "Return the corrected JSON object only."},
                ]
        raise AssessmentError(f"Model returned invalid JSON after retries: {last_error}")