import json
import time
from dataclasses import dataclass
from openai import OpenAI

from app.config import settings

class LLMUnavailable(Exception):
    """Bütün provayderlər sınadı."""

@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    latency_ms: int

PROVIDERS = [
    ("groq", "https://api.groq.com/openai/v1",
     "llama-3.3-70b-versatile", settings.groq_api_key),
    ("nvidia", "https://integrate.api.nvidia.com/v1",
     "meta/llama-3.3-70b-instruct", settings.nvidia_api_key),
    ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai",
     "gemini-2.0-flash", settings.gemini_api_key),
    ("cerebras", "https://api.cerebras.ai/v1",
     "llama-3.3-70b", settings.cerebras_api_key),
]

def _safe_json_parse(text: str) -> dict:
    """``` bloklarını təmizləyib JSON kimi oxuyur."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("```")[1]
        if cleaned.startswith("json"):
            cleaned = cleaned[4:]
    return json.loads(cleaned.strip())

def chat(messages: list[dict], json_mode: bool = False) -> LLMResult:
    """Sıra ilə provayderləri sınayır, ilk uğurlu cavabı qaytarır."""
    for name, base_url, model, api_key in PROVIDERS:
        if not api_key:
            continue
        started = time.perf_counter()
        try:
            client = OpenAI(api_key=api_key, base_url=base_url)
            resp = client.chat.completions.create(model=model, messages=messages, timeout=30)
            text = resp.choices[0].message.content
            if json_mode:
                _safe_json_parse(text)
            latency = int((time.perf_counter() - started) * 1000)
            return LLMResult(text=text, provider=name, model=model, latency_ms=latency)
        except Exception as e:
            print(f"[llm] {name} failed: {type(e).__name__}: {e}")
            continue
    raise LLMUnavailable("All providers failed")