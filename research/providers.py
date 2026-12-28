"""Direct JSON adapters, one independent HTTP request per model turn.

No SDKs, redirects, provider substitutions, or tool calls. Never log request
contents, credentials, model text, or upstream error bodies.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import time
import urllib.error
import urllib.request

NAMES = ("claude", "gpt", "gemini")
_CONFIG = {
    "claude": ("ANTHROPIC_API_KEY", "claude-haiku-5-5"),
    "gpt": ("OPENAI_API_KEY", "gpt-5.4-mini"),
    "gemini": ("GEMINI_API_KEY", "gemini-3.5-flash-lite"),
}
_RETRYABLE = {408, 429, 500, 502, 503, 504, 529}
_MAX_BYTES = 4 * 1024 * 1024


class ProviderError(RuntimeError):
    """Safe to surface in job logs."""


def model(name: str) -> str:
    if name not in NAMES:
        raise ProviderError("不支持的模型供应商")
    var = name.upper() + "_MODEL"
    value = os.environ.get(var, "").strip() or _CONFIG[name][1]
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,119}", value):
        raise ProviderError(f"{var} 应为模型短名称，不能包含 URL 或路径")
    return value


def _key(name: str) -> str:
    var = _CONFIG[name][0]
    value = os.environ.get(var, "").strip()
    if not value or not value.isascii() or not value.isprintable():
        raise ProviderError(f"{var} 缺失或格式错误")
    return value


def preflight() -> None:
    missing = [key for key, _ in _CONFIG.values() if not os.getenv(key, "").strip()]
    if missing:
        raise ProviderError("缺少必需的 API 密钥 " + ", ".join(missing))
    for name in NAMES:
        model(name)
        _key(name)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _post(name: str, url: str, headers: dict, body: dict) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    opener = urllib.request.build_opener(_NoRedirect())
    for attempt in range(2):
        wait = 2
        try:
            with opener.open(request, timeout=90) as response:
                raw = response.read(_MAX_BYTES + 1)
            break
        except urllib.error.HTTPError as exc:
            exc.close()
            if attempt or exc.code not in _RETRYABLE:
                raise ProviderError(f"{name} HTTP {exc.code}") from None
            delay = (exc.headers or {}).get("Retry-After", "").strip()
            if delay.isdecimal():
                if len(delay) > 3 or int(delay) > 20:
                    raise ProviderError(f"{name} HTTP {exc.code}，请稍后再试") from None
                wait = max(2, int(delay))
        except (OSError, http.client.HTTPException):
            if attempt:
                raise ProviderError(f"{name} 网络连接失败或超时") from None
        time.sleep(wait)
    if len(raw) > _MAX_BYTES:
        raise ProviderError(f"{name} 返回内容过大")
    try:
        doc = json.loads(raw)
    except (ValueError, RecursionError):
        raise ProviderError(f"{name} 未返回有效 API 数据") from None
    if not isinstance(doc, dict) or doc.get("error"):
        raise ProviderError(f"{name} API 返回错误")
    return doc


def _text(name: str, doc: dict) -> str:
    error = ProviderError(f"{name} 输出不完整、被拒绝或不含文本")
    try:
        if name == "claude":
            if doc.get("stop_reason") != "end_turn":
                raise error
            parts = doc["content"]
            if any(p.get("type") == "refusal" for p in parts):
                raise error
            texts = [p["text"] for p in parts if p["type"] == "text"]
        elif name == "gpt":
            if doc.get("status") != "completed" or doc.get("incomplete_details"):
                raise error
            texts = []
            for item in doc["output"]:
                if item["type"] != "message":
                    continue
                if item.get("status", "completed") != "completed":
                    raise error
                for part in item["content"]:
                    if part["type"] != "output_text":
                        raise error
                    texts.append(part["text"])
        else:
            if doc.get("promptFeedback", {}).get("blockReason"):
                raise error
            candidate = doc["candidates"][0]
            if candidate.get("finishReason") != "STOP":
                raise error
            texts = [p["text"] for p in candidate["content"]["parts"] if not p.get("thought")]
        value = "".join(texts).strip()
    except (KeyError, TypeError, AttributeError, IndexError):
        raise error from None
    if not value:
        raise error
    return value


def _unique(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _invalid_number(_: str) -> None:
    raise ValueError


def ask(name: str, system: str, prompt: str, max_tokens: int = 3200) -> dict:
    """Return exactly one JSON object. The caller validates the round's schema."""
    selected = model(name)
    key = _key(name)
    system += "\nReturn one valid JSON object only. No Markdown or commentary."
    if name == "claude":
        url = "https://api.anthropic.com/v1/messages"
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        body = {
            "model": selected,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
        }
        # Only set model-specific options on models that explicitly support them.
        if selected == "claude-haiku-5-5":
            body["thinking"] = {"type": "disabled"}
    elif name == "gpt":
        url = "https://api.openai.com/v1/responses"
        headers = {"Authorization": "Bearer " + key}
        body = {
            "model": selected,
            "instructions": system,
            "input": prompt + "\nOutput JSON only.",
            "max_output_tokens": max_tokens,
            "text": {"format": {"type": "json_object"}},
            "store": False,
        }
        if selected == "gpt-5.4-mini":
            body["reasoning"] = {"effort": "none"}
    else:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{selected}:generateContent"
        headers = {"x-goog-api-key": key}
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "maxOutputTokens": max_tokens,
                "responseMimeType": "application/json",
            },
        }
        if selected == "gemini-3.5-flash-lite":
            body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": "MINIMAL"}
    value = _text(name, _post(name, url, headers, body))
    fence = re.fullmatch(r"```(?:json)?\s*(\{.*\})\s*```", value, re.I | re.S)
    try:
        result = json.loads(fence[1] if fence else value, object_pairs_hook=_unique,
                            parse_constant=_invalid_number)
        if not isinstance(result, dict):
            raise ValueError
        json.dumps(result, allow_nan=False, ensure_ascii=False).encode("utf-8")
    except (ValueError, RecursionError):
        raise ProviderError(f"{name} 未输出单一合法 JSON 对象") from None
    return result
