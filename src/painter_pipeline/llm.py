from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from .config import Settings


class LLMError(RuntimeError):
    pass


class LLMOutputError(LLMError):
    pass


@dataclass
class ChatResult:
    content: str
    reasoning: str
    finish_reason: str | None
    usage: dict[str, Any]
    model: str | None
    raw: dict[str, Any]
    elapsed_s: float


class LocalLLM:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        headers = {"Content-Type": "application/json"}
        if settings.api_key:
            headers["Authorization"] = f"Bearer {settings.api_key}"
        self._client = httpx.Client(
            base_url=settings.llm_base_url.rstrip("/") + "/",
            headers=headers,
            timeout=httpx.Timeout(settings.llm_timeout_s, connect=10.0),
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "LocalLLM":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str,
        max_tokens: int,
        temperature: float = 0.0,
        timeout: float | None = None,
    ) -> ChatResult:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": int(max_tokens),
            "stream": False,
        }
        # Turn hidden thinking off: the brief is a short JSON object, and on the local Gemma model "low" or
        # enable_thinking alone still produced ~1,000 reasoning tokens per brief. Only "none" switches it off
        # in LM Studio (about 7 s per brief instead of 22 s). chat_template_kwargs covers llama.cpp servers.
        # Set PAINTER_LLM_LOW_REASONING=false to omit these hints and let the model think.
        if self.settings.llm_low_reasoning:
            payload["reasoning_effort"] = "none"
            payload["chat_template_kwargs"] = {"enable_thinking": False}
        started = time.monotonic()
        try:
            response = self._client.post(
                "chat/completions",
                json=payload,
                timeout=httpx.Timeout(timeout or self.settings.llm_timeout_s, connect=10.0),
            )
        except httpx.HTTPError as exc:
            raise LLMError(f"Local LLM request failed: {exc}") from exc
        elapsed = round(time.monotonic() - started, 3)
        if response.status_code >= 400:
            body = response.text[:2500]
            raise LLMError(f"Local LLM HTTP {response.status_code}: {body}")
        try:
            data = response.json()
        except ValueError as exc:
            raise LLMError(f"Local LLM returned non-JSON HTTP content: {response.text[:800]}") from exc
        choices = data.get("choices") or []
        if not choices:
            raise LLMOutputError(f"Local LLM response has no choices: {json.dumps(data, ensure_ascii=False)[:800]}")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if isinstance(content, list):
            content = "\n".join(
                str(part.get("text", "")) for part in content if isinstance(part, dict) and part.get("type") in {"text", "output_text"}
            )
        if content is None:
            content = ""
        reasoning = message.get("reasoning_content") or data.get("reasoning_content") or ""
        return ChatResult(
            content=str(content),
            reasoning=str(reasoning),
            finish_reason=choices[0].get("finish_reason"),
            usage=data.get("usage") or {},
            model=data.get("model"),
            raw=data,
            elapsed_s=elapsed,
        )


def extract_json_object(text: str) -> dict[str, Any]:
    """Accept a raw/fenced JSON object and repair one observed quote typo."""
    stripped = (text or "").strip()
    if not stripped:
        raise LLMOutputError("model returned empty content")
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()
    repaired = stripped
    repair_notes: list[str] = []
    try:
        value = json.loads(repaired)
    except json.JSONDecodeError as original_error:
        # Gemma 4 in Bionic twice emitted the otherwise valid field separator
        # `,""scores":`. Remove only that duplicated quote before a known-looking
        # object key; all values and identities remain untouched and validated.
        repaired, count = re.subn(r',(\s*)""([A-Za-z_][A-Za-z0-9_]*)":', r',\1"\2":', repaired)
        if count:
            repair_notes.append(f"removed duplicated quote before {count} object key(s)")
        repaired, count2 = re.subn(r',(\s*)""([A-Za-z_][A-Za-z0-9_]*)""\s*:', r',\1"\2":', repaired)
        if count2:
            repair_notes.append(f"removed duplicated quotes around {count2} object key(s)")
        repaired, count3 = re.subn(r',(\s*[}\]])', r'\1', repaired)
        if count3:
            repair_notes.append(f"removed {count3} trailing comma(s)")
        try:
            value = json.loads(repaired)
        except json.JSONDecodeError:
            start = repaired.find("{")
            if start < 0:
                raise LLMOutputError("model content contains no JSON object")
            try:
                value, _end = json.JSONDecoder().raw_decode(repaired[start:])
            except json.JSONDecodeError as exc:
                raise LLMOutputError(f"could not parse JSON from model content: {exc}") from exc
    if not isinstance(value, dict):
        raise LLMOutputError("model JSON is not an object")
    if repair_notes:
        value["_json_repair_notes"] = repair_notes
    return value
