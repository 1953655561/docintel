"""复核 Agent：不生成内容，只判断"这段回答能不能交付"。

四条检查，任何一条不过就降级：
1. 引用完整性 —— 有结论没有 [n]；
2. 引用有效性 —— [n] 超出证据条数；
3. 数字落地 —— 答案里的数字在证据里找不到（幻觉高发区）；
4. 长度下限 —— 少于 10 字视为无效回答。
"""
from __future__ import annotations

import re

from ..models import ReviewResult

_CITATION = re.compile(r"\[(\d{1,2})\]")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_NO_ANSWER = ("无法回答", "未找到", "没有相关", "资料不足")


def review(answer_text: str, contexts: list[str]) -> ReviewResult:
    text = (answer_text or "").strip()
    if not text:
        return ReviewResult("needs_human", ["回答为空"])

    if any(k in text for k in _NO_ANSWER):
        return ReviewResult("no_answer", ["模型明确表示资料不足"])

    cited = [int(n) for n in _CITATION.findall(text)]
    if not cited:
        return ReviewResult("needs_human", ["结论未标注引用编号"])
    if max(cited) > len(contexts):
        return ReviewResult("reject", [f"引用编号 [{max(cited)}] 超出证据范围（共 {len(contexts)} 条）"])

    if len(text) < 10:
        return ReviewResult("needs_human", ["回答过短，信息量不足"])

    joined = "\n".join(contexts)
    numbers = _NUMBER.findall(text)
    missing = [n for n in numbers if n not in joined]
    if numbers and len(missing) / len(numbers) > 0.3:
        return ReviewResult("needs_human", [f"数字未在资料中出现：{', '.join(missing[:3])}"])

    return ReviewResult("pass", [])
