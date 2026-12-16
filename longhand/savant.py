"""Thin client for SubQ Savant (OpenAI-compatible Chat Completions).

Stdlib only: urllib. One request = one prompt, with room to retry on 429/5xx.
The API key is read from SUBQ_API_KEY; the base URL and model can be overridden
for an OpenAI-compatible proxy the operator already pays for.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass


@dataclass
class Reply:
    text: str
    usage: dict
    finish_reason: str | None
    seconds: float
    attempts: int


class SavantError(RuntimeError):
    pass


KEY_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")


def _var(name: str) -> str:
    """Environment first, then the repo's own .env (gitignored)."""
    v = os.environ.get(name)
    if v:
        return v
    if os.path.exists(KEY_FILE):
        for line in open(KEY_FILE, encoding="utf-8"):
            line = line.strip()
            if line.startswith("export "):
                line = line[7:]
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, val = line.partition("=")
            if k.strip() == name:
                return val.strip().strip('"').strip("'")
    return ""


class Savant:
    def __init__(self, key: str | None = None, base_url: str | None = None,
                 model: str | None = None, timeout: int = 1800):
        self.key = key or _var("SUBQ_API_KEY")
        if not self.key:
            raise SavantError("SUBQ_API_KEY is not set (env or .env in the repo)")
        self.base = (base_url or _var("SUBQ_BASE_URL") or "https://api.subq.ai/v1").rstrip("/")
        self.model = model or _var("SUBQ_MODEL") or "subq-savant-1.4"
        self.timeout = timeout

    def chat(self, system: str, user: str, max_tokens: int = 8000,
             temperature: float | None = None, retries: int = 3) -> Reply:
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": max_tokens,
        }
        if temperature is not None:
            body["temperature"] = temperature
        data = json.dumps(body).encode("utf-8")
        headers = {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"}
        last = None
        for attempt in range(1, retries + 1):
            t0 = time.monotonic()
            req = urllib.request.Request(self.base + "/chat/completions", data=data, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    js = json.loads(r.read().decode("utf-8"))
                choice = (js.get("choices") or [{}])[0]
                msg = choice.get("message") or {}
                text = msg.get("content") or ""
                return Reply(
                    text=text,
                    usage=js.get("usage") or {},
                    finish_reason=choice.get("finish_reason"),
                    seconds=round(time.monotonic() - t0, 1),
                    attempts=attempt,
                )
            except urllib.error.HTTPError as e:
                detail = ""
                try:
                    detail = e.read().decode("utf-8")[:500]
                except Exception:
                    pass
                last = f"HTTP {e.code}: {detail}"
                if e.code == 429 and attempt < retries:
                    time.sleep(15 * attempt)
                    continue
                if e.code in (500, 502, 503, 504) and attempt < retries:
                    time.sleep(2 ** attempt)
                    continue
                raise SavantError(last) from e
            except (urllib.error.URLError, TimeoutError) as e:
                last = f"{type(e).__name__}: {e}"
                if attempt < retries:
                    time.sleep(2 ** attempt)
                    continue
                raise SavantError(last) from e
        raise SavantError(last or "request failed")
