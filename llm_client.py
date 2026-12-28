"""
It is an LLM client and I have set 2 fallback AI providers to prevent failing.
It is using openAI chat format here for all 3 providers.
The preset questions works without provider keys, so app still runs without internet.
Keys are in the env file
"""

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

PROVIDERS = [
    # LLM provider name, environment variable, base url and default model
    ("Gemini", "GEMINI_API_KEY",
     "https://generativelanguage.googleapis.com/v1beta/openai",
     "gemini-3.5-flash-lite"),
    ("Groq", "GROQ_API_KEY",
     "https://api.groq.com/openai/v1",
     "openai/gpt-oss-20b"),
    ("OpenRouter", "OPENROUTER_API_KEY",
     "https://openrouter.ai/api/v1",
     "nvidia/nemotron-3-ultra-550b:free"),
]


def load_env() -> None:
    env_path = Path(__file__).with_name(".env")
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


def ask_llm(system: str, user: str) -> tuple[str, str] | None:
    """Returns (provider_name, reply_text), or None if every provider fails."""
    load_env()
    for name, env_var, base_url, model in PROVIDERS:
        api_key = os.environ.get(env_var)
        if not api_key:
            continue
        model = os.environ.get(f"{name.upper()}_MODEL", model)
        payload = json.dumps({
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0,
        }).encode("utf-8")
        request = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
                # as some llm providers block python agents, I decided to use the browser one
                "User-Agent": "Mozilla/5.0",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                data = json.loads(response.read().decode("utf-8"))
            return name, data["choices"][0]["message"]["content"]
        except (urllib.error.URLError, KeyError, IndexError, TimeoutError):
            continue
    return None
