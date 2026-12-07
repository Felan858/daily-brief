"""AI 提供方。优先用 Google Gemini（免费额度，不用绑卡）；也支持 Claude（付费）。
都没有配置时返回 None → 用免费模式。"""
from __future__ import annotations

import json
import logging
import os
import time

import requests

log = logging.getLogger(__name__)

DEFAULT_GEMINI_MODELS = ["gemini-flash-latest", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-flash-lite-latest"]
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def pick_provider(cfg: dict) -> str | None:
    pref = str((cfg.get("llm") or {}).get("provider", "auto")).lower()
    has_gemini = bool(os.environ.get("GEMINI_API_KEY"))
    has_claude = bool(os.environ.get("ANTHROPIC_API_KEY"))
    if pref == "none":
        return None
    if pref == "gemini":
        return "gemini" if has_gemini else None
    if pref == "claude":
        return "claude" if has_claude else None
    return "gemini" if has_gemini else "claude" if has_claude else None


def parse_json(text: str) -> dict:
    t = text.strip()  # 就算外面包了 markdown 代码块，也只取第一个 { 到最后一个 } 之间
    start, end = t.find("{"), t.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("回复里没有 JSON")
    return json.loads(t[start:end + 1])


def call_gemini(system: str, user: str, cfg: dict) -> tuple[dict, str]:
    key = os.environ["GEMINI_API_KEY"]
    models = (cfg.get("llm") or {}).get("gemini_models") or DEFAULT_GEMINI_MODELS
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 32768},
    }
    last = "没有可用模型"
    for model in models:
        for attempt in range(2):
            try:
                r = requests.post(
                    GEMINI_URL.format(model=model),
                    headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                    json=body,
                    timeout=300,
                )
            except requests.RequestException as exc:
                last = f"{model}: {type(exc).__name__}"
                time.sleep(5)
                continue
            if r.status_code == 429 or r.status_code >= 500:  # 限流 / 服务繁忙：等一下再试
                last = f"{model}: HTTP {r.status_code} {r.text[:200]}"
                log.warning("Gemini %s", last)
                time.sleep(40 if r.status_code == 429 else 10)
                continue
            if r.status_code != 200:  # 模型不存在等：换下一个模型
                last = f"{model}: HTTP {r.status_code} {r.text[:300]}"
                log.warning("Gemini %s", last)
                break
            data = r.json()
            cand = (data.get("candidates") or [{}])[0]
            text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought"))
            try:
                result = parse_json(text)
            except ValueError as exc:
                last = f"{model}: 解析失败（{exc}），finishReason={cand.get('finishReason')}"
                log.warning("Gemini %s", last)
                break
            usage = data.get("usageMetadata") or {}
            log.info("Gemini %s：输入 %s tokens，输出 %s tokens", model,
                     usage.get("promptTokenCount"), usage.get("candidatesTokenCount"))
            return result, f"Gemini（{data.get('modelVersion') or model}）"
    raise RuntimeError(f"Gemini 调用失败：{last}")


def call_claude(system: str, user: str, tool: dict, cfg: dict) -> tuple[dict, str]:
    import anthropic

    llm = cfg.get("llm") or {}
    model = llm.get("claude_model") or llm.get("model") or "claude-sonnet-5-5"
    client = anthropic.Anthropic(max_retries=3, timeout=600)
    resp = client.messages.create(
        model=model,
        max_tokens=12000,
        system=system,
        tools=[tool],
        tool_choice={"type": "tool", "name": tool["name"]},
        messages=[{"role": "user", "content": user}],
    )
    for block in resp.content:
        if block.type == "tool_use":
            usage = getattr(resp, "usage", None)
            if usage:
                log.info("Claude 用量：输入 %s tokens，输出 %s tokens", usage.input_tokens, usage.output_tokens)
            return block.input, f"Claude（{model}）"
    raise RuntimeError("Claude 没有返回结构化结果")
