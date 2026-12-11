"""LLM 协议与工厂。

设计要点：上层（Agent）只依赖 `LLM.complete()`，不关心背后是哪家模型。
这样离线 mock、OpenAI 兼容接口、将来的本地 Ollama 都能直接替换，
也是"未配置 key 也能跑通全链路"的实现基础。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


class LLMError(RuntimeError):
    """LLM 调用失败的基类。"""


class LLMUnavailable(LLMError):
    """网络 / 服务端错误，调用方可降级。"""


class LLMNotConfigured(LLMError):
    """缺少 API Key 等配置。"""


@dataclass
class LLMResult:
    text: str
    provider: str = "mock"
    usage: dict[str, int] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class LLM(Protocol):
    name: str

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        contexts: list[str] | None = None,
        question: str | None = None,
    ) -> LLMResult:
        ...


def get_llm(settings: Any) -> LLM:
    """按配置返回实现；openai 模式下缺 key 自动降级为 mock。"""
    from .mock import MockLLM
    from .openai_compat import OpenAICompatLLM

    if getattr(settings, "llm_provider", "mock") == "openai" and getattr(settings, "llm_api_key", ""):
        return OpenAICompatLLM(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            timeout=settings.llm_timeout,
        )
    return MockLLM()
