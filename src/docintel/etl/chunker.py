"""分块器：先按 Markdown 标题切节，再按段落累积到长度上限。

为什么要带 overlap：一句结论常跨段落，硬切会把上下文截断，
检索命中后模型拿到的证据不完整，答案就会"看起来对、其实缺条件"。
"""
from __future__ import annotations

import re

from ..models import Chunk

_HEADING = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)


def split_sections(text: str, default_section: str = "") -> list[tuple[str, str]]:
    """返回 [(小节标题, 正文)]；没有标题时整篇作为一节。"""
    matches = list(_HEADING.finditer(text))
    if not matches:
        return [(default_section, text.strip())]

    sections: list[tuple[str, str]] = []
    head = text[: matches[0].start()].strip()
    if head:
        sections.append((default_section, head))

    for i, match in enumerate(matches):
        title = match.group(2).strip()
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        if body:
            sections.append((title, body))
    return sections


def _hard_split(paragraph: str, size: int) -> list[str]:
    return [paragraph[i:i + size] for i in range(0, len(paragraph), size)]


def chunk_section(
    section: str,
    body: str,
    *,
    doc_id: int,
    source: str,
    seq_start: int = 0,
    size: int = 400,
    overlap: int = 80,
) -> list[Chunk]:
    paragraphs: list[str] = []
    for raw in body.split("\n\n"):
        para = raw.strip()
        if not para:
            continue
        paragraphs.extend(_hard_split(para, size) if len(para) > size else [para])

    chunks: list[Chunk] = []
    buf = ""
    for para in paragraphs:
        if not buf:
            buf = para
        elif len(buf) + 2 + len(para) <= size:
            buf = f"{buf}\n\n{para}"
        else:
            chunks.append(Chunk(doc_id=doc_id, seq=seq_start + len(chunks), text=buf, section=section, source=source))
            tail = buf[-overlap:] if overlap > 0 else ""
            buf = f"{tail}\n{para}".strip() if tail else para
    if buf.strip():
        chunks.append(Chunk(doc_id=doc_id, seq=seq_start + len(chunks), text=buf, section=section, source=source))
    return chunks


def chunk_document(
    text: str,
    *,
    doc_id: int,
    source: str,
    default_section: str = "",
    size: int = 400,
    overlap: int = 80,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for section, body in split_sections(text, default_section):
        chunks.extend(
            chunk_section(section, body, doc_id=doc_id, source=source,
                          seq_start=len(chunks), size=size, overlap=overlap)
        )
    return chunks
