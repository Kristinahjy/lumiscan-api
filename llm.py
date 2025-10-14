import os, time, json, re, requests
from typing import Any, Dict, Optional

# ---- Config from env ----
API_BASE = os.getenv("LLM_API_BASE", "https://openrouter.ai/api/v1")
API_KEY = os.getenv("LLM_API_KEY", "")
MODEL = os.getenv("LLM_MODEL", "openai/gpt-4o-mini")
TIMEOUT = int(os.getenv("LLM_TIMEOUT_SECONDS", "60"))
MAX_RETRIES = int(os.getenv("LLM_MAX_RETRIES", "3"))
BACKOFF_BASE = float(os.getenv("LLM_BACKOFF_BASE", "0.8"))  # seconds

HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json",
    "Accept": "application/json",
    # Optional OpenRouter routing metadata:
    "HTTP-Referer": os.getenv("APP_PUBLIC_URL", "http://localhost:8000"),
    "X-Title": os.getenv("APP_TITLE", "LumiScan"),
}

_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)

def _unwrap_fences(s: str) -> str:
    m = _FENCE.match(s.strip())
    return m.group(1).strip() if m else s.strip()

def _post_with_retries(url: str, json_payload: Dict[str, Any]) -> requests.Response:
    """POST with simple exponential backoff on 429/5xx/connection errors."""
    last_err = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.post(url, headers=HEADERS, json=json_payload, timeout=TIMEOUT)
            # Retry on rate-limit or transient server errors
            if resp.status_code in (429, 500, 502, 503, 504):
                last_err = RuntimeError(f"LLM HTTP {resp.status_code}: {resp.text[:200]}")
                time.sleep(BACKOFF_BASE * (2 ** (attempt - 1)))
                continue
            resp.raise_for_status()
            return resp
        except requests.RequestException as e:
            last_err = e
            # network/timeout → backoff
            if attempt < MAX_RETRIES:
                time.sleep(BACKOFF_BASE * (2 ** (attempt - 1)))
            else:
                raise
    # Shouldn’t reach here
    raise last_err or RuntimeError("Unknown LLM error")

def chat_complete(
    system: str,
    user: str,
    model: Optional[str] = None,
    temperature: float = 0.2,
    enforce_json: bool = False,
) -> str:
    """
    Send a chat completion request. Returns the raw model content string.
    - enforce_json=True: requests JSON output via response_format (OpenAI-compatible models).
    """
    if not API_KEY:
        raise RuntimeError("LLM_API_KEY is missing. Set it in your environment (.env).")

    model_to_use = model or MODEL
    payload: Dict[str, Any] = {
        "model": model_to_use,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": temperature,
    }

    # Ask for JSON if supported; ignored by some non-OpenAI models but harmless
    if enforce_json:
        payload["response_format"] = {"type": "json_object"}

    resp = _post_with_retries(f"{API_BASE}/chat/completions", payload)
    data = resp.json()
    content = data["choices"][0]["message"]["content"]
    return content

def chat_complete_json(
    system: str,
    user: str,
    model: Optional[str] = None,
    temperature: float = 0.2,
    strict: bool = False,
) -> Dict[str, Any]:
    """
    Requests JSON output and parses it.
    - strict=True: raise on JSON parse error; otherwise return {}.
    """
    raw = chat_complete(system, user, model=model, temperature=temperature, enforce_json=True)
    raw = _unwrap_fences(raw)
    try:
        return json.loads(raw)
    except Exception as e:
        if strict:
            raise
        return {}

import json, re

_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)

def _unwrap_fences(s: str) -> str:
    m = _FENCE.match(s.strip())
    return m.group(1).strip() if m else s.strip()

def chat_complete_json(system: str, user: str, model: str = None, temperature: float = 0.2, strict: bool = False):
    """
    Request JSON output from the LLM and parse it into a Python dict.
    - strict=True will raise an error if parsing fails.
    """
    raw = chat_complete(system, user, model=model, temperature=temperature)
    raw = _unwrap_fences(raw)
    try:
        return json.loads(raw)
    except Exception as e:
        if strict:
            raise
        return {}

