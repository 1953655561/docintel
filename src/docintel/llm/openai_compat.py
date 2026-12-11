"""OpenAI 兼容接口实现（DeepSeek / Qwen / GPT 均可）。

只用标准库 urllib：核心链路不额外背一个 SDK 依赖，
超时、重试、错误分类都自己控制，行为更可预期。
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from .base import LLMResult, LLMUnavailable


class OpenAICompatLLM:
    def __init__(self, base_url: str, api_key: str, model: str,
                 timeout: float = 30.0, retries: int = 1) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.retries = retries
        self.name = f"openai-compat:{model}"

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        contexts: list[str] | None = None,
        question: str | None = None,
    ) -> LLMResult:
        payload = json.dumps({
            "model": self.model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": 600,
        }).encode("utf-8")

        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            req = urllib.request.Request(
                f"{self.base_url}/chat/completions",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
                usage = data.get("usage") or {}
                return LLMResult(
                    text=text.strip(),
                    provider=self.name,
                    usage={
                        "input_tokens": int(usage.get("prompt_tokens", 0)),
                        "output_tokens": int(usage.get("completion_tokens", 0)),
                    },
                    raw={"model": data.get("model", self.model)},
                )
            except urllib.error.HTTPError as exc:
                last_error = exc
                if exc.code < 500:          # 4xx 重试没意义，直接失败
                    raise LLMUnavailable(f"HTTP {exc.code}: {exc.reason}") from exc
            except (urllib.error.URLError, TimeoutError) as exc:
                last_error = exc
            if attempt < self.retries:
                time.sleep(0.8 * (attempt + 1))

        raise LLMUnavailable(f"LLM 调用失败：{last_error}")
