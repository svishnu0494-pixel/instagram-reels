"""FreeLLMAPI (github.com/tashfeenahmed/freellmapi): free backup writer for Reel scripts.

The GitHub job starts FreeLLMAPI's Docker image on 127.0.0.1:3001 (scripts/freellmapi_start.sh) when free
provider keys (Groq, Cerebras, OpenRouter) are set as secrets, and exports FREELLMAPI_URL + FREELLMAPI_KEY.
It is an OpenAI-compatible router over many free tiers, used after Gemini and before paid Claude Haiku.
"""
import json
import re

import requests

from .config import env


def available() -> bool:
    return bool(env("FREELLMAPI_URL", required=False) and env("FREELLMAPI_KEY", required=False))


def _post(body: dict) -> requests.Response:
    return requests.post(env("FREELLMAPI_URL").rstrip("/") + "/v1/chat/completions", json=body, timeout=240,
                         headers={"Authorization": f"Bearer {env('FREELLMAPI_KEY')}"})


def _parse(text: str) -> dict:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        text = fenced.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise RuntimeError(f"FreeLLMAPI returned no JSON object: {text[:300]}")
    return json.loads(text[start:end + 1])


def ask_json(model: str, system: str, prompt: str, schema: dict) -> dict:
    """JSON that follows `schema`. Asks for strict json_schema output first; models that can't do that get
    json_object mode with the schema written into the prompt."""
    messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
    body = {"model": model, "messages": messages, "temperature": 0.9,
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "reel", "strict": True, "schema": schema}}}
    r = _post(body)
    if not r.ok:
        print(f"FreeLLMAPI json_schema mode refused ({r.status_code}); retrying in json_object mode")
        body["messages"] = [{"role": "system", "content": system + "\n\nReply with ONE JSON object only, no other "
                             "text, matching this JSON schema:\n" + json.dumps(schema)},
                            {"role": "user", "content": prompt}]
        body["response_format"] = {"type": "json_object"}
        r = _post(body)
    if not r.ok:
        raise RuntimeError(f"FreeLLMAPI error {r.status_code}: {r.text[:400]}")
    print(f"::notice title=Script written by FreeLLMAPI::via {r.headers.get('X-Routed-Via', r.json().get('model', '?'))}")
    out = _parse(r.json()["choices"][0]["message"]["content"] or "")
    missing = [k for k in schema.get("required", []) if k not in out]
    if missing:
        raise RuntimeError(f"FreeLLMAPI script is missing {missing}")
    return out
