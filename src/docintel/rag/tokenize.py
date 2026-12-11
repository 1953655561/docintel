"""轻量分词：英文/数字按词，中文按「单字 + 相邻二字」。

不引 jieba，原因有两个：
1. 核心链路要零依赖、离线可跑；
2. 检索评测要可复现 —— 词典分词版本一升级，指标就会漂。

中文二字切分（bigram）对短查询召回已经够用，代价是索引体积略大。
只在连续的中文片段内切二字，避免标点两侧的字被硬拼成词。
"""
from __future__ import annotations

import re

_ASCII_TOKEN = re.compile(r"[a-z0-9_]+")
_CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")


def tokenize(text: str) -> list[str]:
    if not text:
        return []
    lowered = text.lower()
    tokens: list[str] = _ASCII_TOKEN.findall(lowered)
    for run in _CJK_RUN.findall(lowered):
        tokens.extend(run)                                        # 单字：兜住长词漏召回
        tokens.extend(run[i:i + 2] for i in range(len(run) - 1))  # 二字：主要召回单位
    return tokens


def unique_tokens(text: str) -> list[str]:
    seen: dict[str, None] = {}
    for tok in tokenize(text):
        seen.setdefault(tok, None)
    return list(seen)
