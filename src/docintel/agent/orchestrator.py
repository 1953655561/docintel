"""编排器：检索 → 生成 → 复核 →（不过则收紧提示词重试一次）→ 结论。

三个工程上的取舍：
- 复核不过不是抛错，而是带 verdict 返回，前端/接口可据此决定"展示 / 转人工"；
- LLM 不可用时自动降级到离线 mock，而不是整个问答挂掉；
- trace 记录每一步，出问题能定位是检索没召回，还是模型没守住引用。
"""
from __future__ import annotations

import time

from ..llm.base import LLM, LLMUnavailable
from ..llm.mock import MockLLM
from ..llm.prompts import build_messages
from ..models import Answer, Citation
from ..rag.index import HybridIndex
from .reviewer import review


class Orchestrator:
    def __init__(self, index: HybridIndex, llm: LLM, top_k: int = 4) -> None:
        self.index = index
        self.llm = llm
        self.top_k = top_k

    def ask(self, question: str, top_k: int | None = None) -> Answer:
        started = time.perf_counter()
        k = top_k or self.top_k
        trace: list[str] = []
        answer = Answer(question=question, answer="", provider=getattr(self.llm, "name", "mock"))

        hits = self.index.search(question, top_k=k)
        trace.append(f"retrieve: 命中 {len(hits)} 条（top_k={k}）")
        if not hits:
            answer.answer = "根据现有资料无法回答该问题。"
            answer.verdict = "no_answer"
            answer.latency_ms = round((time.perf_counter() - started) * 1000, 2)
            answer.trace = trace
            return answer

        items = [(c.source, c.section, c.text) for c, _ in hits]
        contexts = [c.text for c, _ in hits]
        answer.citations = [
            Citation(n=i, doc_id=c.doc_id, source=c.source, section=c.section,
                     score=score, snippet=c.text[:160].replace("\n", " "))
            for i, (c, score) in enumerate(hits, start=1)
        ]

        result = self._complete(question, items, strict=False, trace=trace)
        answer.provider = result.provider
        answer.usage = result.usage
        answer.answer = result.text

        verdict = review(result.text, contexts)
        trace.append(f"review: {verdict.verdict}" + (f"（{'；'.join(verdict.reasons)}）" if verdict.reasons else ""))

        if verdict.verdict == "needs_human":
            trace.append("retry: 收紧提示词后重试一次")
            retry = self._complete(question, items, strict=True, trace=trace)
            retry_verdict = review(retry.text, contexts)
            trace.append(f"review(retry): {retry_verdict.verdict}")
            if retry_verdict.ok and not verdict.ok:
                answer.answer = retry.text
                answer.provider = retry.provider
                answer.usage = retry.usage
                verdict = retry_verdict

        answer.verdict = verdict.verdict
        answer.latency_ms = round((time.perf_counter() - started) * 1000, 2)
        answer.trace = trace
        return answer

    def _complete(self, question, items, *, strict: bool, trace: list[str]):
        messages = build_messages(question, items, strict=strict)
        try:
            return self.llm.complete(messages, contexts=[t for _, _, t in items], question=question)
        except LLMUnavailable as exc:
            trace.append(f"llm: 调用失败，降级 mock（{exc}）")
            return MockLLM().complete(messages, contexts=[t for _, _, t in items], question=question)
