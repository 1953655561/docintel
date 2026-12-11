"""LLM 接入层：统一协议 + 离线 mock + OpenAI 兼容实现。"""
from .base import LLM, LLMError, LLMResult, LLMUnavailable, get_llm

__all__ = ["LLM", "LLMError", "LLMResult", "LLMUnavailable", "get_llm"]
