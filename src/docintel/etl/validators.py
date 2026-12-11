"""校验器：入库前的质量门禁。

分级原则：
- error 阻断入库（重复、空文本）——脏数据进了库，后面检索再准也是错的；
- warn 放行但记入报告（过短、超长、疑似乱码）——由人决定要不要补。
"""
from __future__ import annotations

import re

from ..models import Issue, RawDoc

MIN_CHARS = 80
MAX_CHARS = 200_000
_MOJIBAKE = re.compile(r"[\ufffd]|锟斤拷|烫烫烫")


def validate(doc: RawDoc, seen_sha1: set[str]) -> list[Issue]:
    issues: list[Issue] = []

    if not doc.text.strip():
        issues.append(Issue(doc.source, "empty_text", "error", "正文为空"))
        return issues

    if doc.chars < MIN_CHARS:
        issues.append(Issue(doc.source, "too_short", "warn",
                            f"正文仅 {doc.chars} 字，低于 {MIN_CHARS} 字下限"))

    if doc.chars > MAX_CHARS:
        issues.append(Issue(doc.source, "too_long", "warn",
                            f"正文 {doc.chars} 字，超过 {MAX_CHARS} 字，建议拆分"))

    if doc.sha1 and doc.sha1 in seen_sha1:
        issues.append(Issue(doc.source, "duplicate", "error", "内容与已入库文档重复（sha1 相同）"))

    if _MOJIBAKE.search(doc.text):
        issues.append(Issue(doc.source, "mojibake", "warn", "疑似乱码字符，建议核对原始编码"))

    return issues


def has_blocking(issues: list[Issue]) -> bool:
    return any(i.level == "error" for i in issues)
