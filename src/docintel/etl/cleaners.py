"""清洗器：编码归一、去噪、脱敏。

三个动作的顺序很重要：
先做全角/空白归一，噪声行才好用正则识别；最后才脱敏，
否则掩码字符会干扰去重哈希与噪声统计。
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter

_PAGE_NO = re.compile(r"^\s*[-—–\s]*第?\s*\d{1,4}\s*页?\s*[-—–\s]*$")
_SEP_LINE = re.compile(r"^\s*[-=_*]{3,}\s*$")
_MULTI_BLANK = re.compile(r"\n{3,}")
_TRAILING_WS = re.compile(r"[ \t]+$", re.MULTILINE)

_PHONE = re.compile(r"\b(1[3-9]\d)\d{4}(\d{4})\b")
_EMAIL = re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*(@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
_ID_CARD = re.compile(r"\b(\d{6})\d{8}(\d{3}[0-9Xx])\b")

_FULLWIDTH = {ord(c): ord(c) - 0xFEE0 for c in
              "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ"
              "ａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ"}
_FULLWIDTH.update({ord("　"): ord(" "), ord("：") : ord(":"), ord("，"): ord(",")})


def normalize(text: str) -> str:
    """全角转半角（数字/字母/部分标点）+ 空白归一。"""
    text = text.replace("\ufeff", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.translate(_FULLWIDTH)
    text = _TRAILING_WS.sub("", text)
    return _MULTI_BLANK.sub("\n\n", text).strip()


def drop_noise(text: str) -> str:
    """去掉页码、分隔线，以及重复出现 ≥3 次的短行（典型页眉/页脚）。"""
    lines = text.split("\n")
    short_counts = Counter(line.strip() for line in lines if 0 < len(line.strip()) <= 30)
    repeated = {line for line, count in short_counts.items() if count >= 3}

    kept: list[str] = []
    for line in lines:
        stripped = line.strip()
        if _PAGE_NO.match(line) or _SEP_LINE.match(line):
            continue
        if stripped and stripped in repeated:
            continue
        kept.append(line)
    return "\n".join(kept).strip()


def mask_pii(text: str) -> tuple[str, int]:
    """手机号 / 邮箱 / 身份证掩码，返回 (文本, 命中数)。"""
    hits = 0

    def _phone(m: re.Match[str]) -> str:
        nonlocal hits
        hits += 1
        return f"{m.group(1)}****{m.group(2)}"

    def _email(m: re.Match[str]) -> str:
        nonlocal hits
        hits += 1
        return f"{m.group(1)}***{m.group(2)}"

    def _id(m: re.Match[str]) -> str:
        nonlocal hits
        hits += 1
        return f"{m.group(1)}********{m.group(2)}"

    text = _PHONE.sub(_phone, text)
    text = _EMAIL.sub(_email, text)
    text = _ID_CARD.sub(_id, text)
    return text, hits


def sha1_of(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def clean(text: str) -> tuple[str, int]:
    """完整清洗链路，返回 (文本, PII 命中数)。"""
    text = normalize(text)
    text = drop_noise(text)
    return mask_pii(text)
