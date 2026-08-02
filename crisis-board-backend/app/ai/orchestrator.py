"""
AI orchestration layer.

Design:
- Claude is the primary analyst (always used if ANTHROPIC_API_KEY is set —
  this is meant to run behind Crisis Board's own Anthropic key).
- If OPENAI_API_KEY / GOOGLE_API_KEY are also set, the same item is sent to
  those models too, and we cross-check: if models agree on category/severity,
  confidence goes up; if they disagree, confidence goes down and we surface
  the primary (Claude) result with a note that models diverged.
- If no provider keys are configured at all, analyze_item() returns a
  low-confidence heuristic result instead of a fabricated AI opinion — the
  pipeline never pretends an unconfigured system produced a real analysis.
"""
import json
import logging
from typing import Optional, Dict, List

from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings
from app.ai.prompts import ANALYSIS_SYSTEM_PROMPT, FORECAST_SYSTEM_PROMPT

logger = logging.getLogger("ai.orchestrator")


def _safe_json_parse(text: str) -> Optional[Dict]:
    try:
        start = text.index("{")
        end = text.rindex("}") + 1
        return json.loads(text[start:end])
    except (ValueError, json.JSONDecodeError):
        logger.warning("Model returned non-JSON output: %.200s", text)
        return None


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
def _call_claude(system: str, user: str) -> Optional[Dict]:
    if not settings.anthropic_api_key:
        return None
    import anthropic
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    resp = client.messages.create(
        model=settings.claude_model,
        max_tokens=500,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    text = "".join(block.text for block in resp.content if block.type == "text")
    return _safe_json_parse(text)


@retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=2, max=8))
def _call_openai(system: str, user: str) -> Optional[Dict]:
    if not settings.openai_api_key:
        return None
    from openai import OpenAI
    client = OpenAI(api_key=settings.openai_api_key)
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        max_tokens=500,
    )
    return _safe_json_parse(resp.choices[0].message.content)


@retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=2, max=8))
def _call_gemini(system: str, user: str) -> Optional[Dict]:
    if not settings.google_api_key:
        return None
    import google.generativeai as genai
    genai.configure(api_key=settings.google_api_key)
    model = genai.GenerativeModel("gemini-1.5-flash", system_instruction=system)
    resp = model.generate_content(user)
    return _safe_json_parse(resp.text)


def analyze_item(raw_item: Dict) -> Dict:
    """Run the ensemble on one raw ingested item. Returns a normalized dict
    ready to become an Event row."""
    user_prompt = f"TITLE: {raw_item.get('title')}\n\nBODY: {raw_item.get('body', '')[:1500]}"

    primary = _call_claude(ANALYSIS_SYSTEM_PROMPT, user_prompt)
    if primary is None:
        # No Anthropic key configured, or the call failed after retries.
        # Fall back to a transparent heuristic rather than a fake AI result.
        return _heuristic_fallback(raw_item)

    secondary_results = []
    if settings.openai_api_key:
        r = _call_openai(ANALYSIS_SYSTEM_PROMPT, user_prompt)
        if r:
            secondary_results.append(("gpt-4o-mini", r))
    if settings.google_api_key:
        r = _call_gemini(ANALYSIS_SYSTEM_PROMPT, user_prompt)
        if r:
            secondary_results.append(("gemini-1.5-flash", r))

    confidence = primary.get("confidence", 55)
    models_used = [settings.claude_model]
    agreement_notes = []
    for model_name, result in secondary_results:
        models_used.append(model_name)
        if result.get("category") == primary.get("category") and result.get("severity") == primary.get("severity"):
            confidence = min(98, confidence + 8)
        else:
            confidence = max(20, confidence - 12)
            agreement_notes.append(f"{model_name} diverged (category={result.get('category')}, severity={result.get('severity')})")

    return {
        "category": primary.get("category", "Other"),
        "country": primary.get("country") or raw_item.get("country"),
        "severity": primary.get("severity", raw_item.get("severity_hint") or "Moderate"),
        "confidence": confidence,
        "summary": primary.get("summary", raw_item.get("title", "")),
        "ai_model": "+".join(models_used),
        "divergence_notes": agreement_notes,
    }


def _heuristic_fallback(raw_item: Dict) -> Dict:
    return {
        "category": raw_item.get("category") or "Other",
        "country": raw_item.get("country"),
        "severity": raw_item.get("severity_hint") or "Moderate",
        "confidence": 30,  # deliberately low — this is not an AI analysis
        "summary": raw_item.get("title", ""),
        "ai_model": "heuristic_no_key",
        "divergence_notes": ["No AI provider key configured — categorized heuristically, not AI-analyzed."],
    }


def generate_forecast(topic: str, window: str, indicators: List[str]) -> Dict:
    """Powers the 'What May Happen Next' engine for a topic (e.g. Pakistan,
    West Asia) and time window (short/medium/long)."""
    user_prompt = (
        f"TOPIC: {topic}\nTIME WINDOW: {window}\n"
        f"RECENT PUBLIC INDICATORS:\n- " + "\n- ".join(indicators)
    )
    result = _call_claude(FORECAST_SYSTEM_PROMPT, user_prompt)
    if result is None:
        return {
            "confidence": 0,
            "key_drivers": [],
            "unknown_factors": ["AI provider not configured"],
            "scenarios": {
                "most_likely": "Forecast unavailable — no AI provider key configured.",
                "alternative": "", "worst_reasonable": "", "best_reasonable": "",
            },
        }
    return result
