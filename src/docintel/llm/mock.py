"""离线 mock 模型：确定性抽取式回答。

存在的意义不是"假装有模型"，而是：
1. 没有 API Key 时全链路仍然可跑（CI、评审、演示都不依赖外网）；
2. 输出确定 —— 同一输入永远同一答案，测试才能断言；
3. 它本身就是一个"检索质量探针"：答案只由命中的原文句子拼成，
   答不好说明检索没召回，而不是模型在编。
"""
from __future__ import annotations

import math
import re
from collections import Counter

from .base import LLMResult
from ..rag.tokenize import tokenize

_SENT_SPLIT = re.compile(r"(?<=[。！？；!?;])\s*|\n+")


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT_SPLIT.split(text) if s and s.strip()]


def _rank(question: str, candidates: list[tuple[int, str]]) -> list[tuple[float, int, str]]:
    """句内 IDF 加权打分。

    为什么不用朴素词重叠：长句天然命中更多词，会把"说了很多但不切题"的句子
    顶到前面。用「该词在候选句里出现的频率」做逆权重后，像"1000""二次审批"
    这种只在个别句子出现的词才会真正决定排序。
    """
    q_tokens = set(tokenize(question))
    if not q_tokens or not candidates:
        return []

    df: Counter[str] = Counter()
    for _, sent in candidates:
        df.update(set(tokenize(sent)))
    n = len(candidates)
    weight = {tok: math.log(1 + n / freq) for tok, freq in df.items()}

    scored: list[tuple[float, int, str]] = []
    for idx, sent in candidates:
        overlap = set(tokenize(sent)) & q_tokens
        if not overlap:
            continue
        score = sum(weight.get(tok, 1.0) for tok in overlap) / (len(q_tokens) ** 0.5)
        scored.append((score, idx, sent))
    return scored


class MockLLM:
    name = "mock"

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        contexts: list[str] | None = None,
        question: str | None = None,
    ) -> LLMResult:
        question = question or self._question_from(messages)
        contexts = contexts or self._contexts_from(messages)

        if not contexts:
            return LLMResult(text="根据现有资料无法回答该问题。", provider=self.name,
                             usage=self._usage(messages, ""))

        candidates: list[tuple[int, str]] = []
        for idx, ctx in enumerate(contexts, start=1):
            for sent in split_sentences(ctx):
                if len(sent) >= 8:
                    candidates.append((idx, sent))

        scored = _rank(question, candidates)
        if not scored:
            return LLMResult(text="根据现有资料无法回答该问题。", provider=self.name,
                             usage=self._usage(messages, ""))

        scored.sort(key=lambda x: (-x[0], x[1]))
        # 第一句无条件取（它就是最佳匹配），后续句子低于「最佳句 45%」的丢掉，
        # 避免把只是共享了"资料"这类泛词的长句硬拼进答案。
        floor = max(2.0, scored[0][0] * 0.45)
        picked: list[tuple[int, str]] = []
        for score, idx, sent in scored:
            if picked and score < floor:
                break
            picked.append((idx, sent))
            if len(picked) == 2:
                break

        body = "；".join(f"{sent.rstrip('。；;，,、')}[{idx}]" for idx, sent in picked)
        text = f"根据资料：{body}。"
        return LLMResult(text=text, provider=self.name, usage=self._usage(messages, text))

    # ---------- 兜底解析（不传 question/contexts 时） ----------
    @staticmethod
    def _question_from(messages: list[dict[str, str]]) -> str:
        for msg in reversed(messages):
            m = re.search(r"问题[:：]\s*(.+)", msg.get("content", ""))
            if m:
                return m.group(1).strip()
        return messages[-1].get("content", "") if messages else ""

    @staticmethod
    def _contexts_from(messages: list[dict[str, str]]) -> list[str]:
        text = messages[-1].get("content", "") if messages else ""
        blocks = re.findall(r"\[(\d+)\]\s*(.+?)(?=\n\[\d+\]|\Z)", text, flags=re.S)
        return [b[1].strip() for b in blocks]

    @staticmethod
    def _usage(messages: list[dict[str, str]], output: str) -> dict[str, int]:
        prompt_chars = sum(len(m.get("content", "")) for m in messages)
        return {
            "input_tokens": max(1, prompt_chars // 4),
            "output_tokens": max(1, len(output) // 4),
        }
