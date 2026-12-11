"""跨模块共享的数据结构（只放数据结构，不放业务逻辑）。"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class RawDoc:
    """抽取阶段的产物：原始文本 + 来源元信息。"""
    source: str                      # 相对路径，作为对外展示的文档标识
    text: str
    ext: str
    chars: int = 0
    sha1: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.chars:
            self.chars = len(self.text)


@dataclass
class Issue:
    """数据质量问题：rule 供统计，level 决定是否阻断入库。"""
    source: str
    rule: str
    level: str                       # error | warn
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Chunk:
    """分块结果：section 会拼进检索文本，提升标题类查询的召回。"""
    doc_id: int
    seq: int
    text: str
    section: str = ""
    source: str = ""
    chunk_id: str = ""

    def __post_init__(self) -> None:
        if not self.chunk_id:
            self.chunk_id = f"{self.doc_id}:{self.seq}"

    @property
    def index_text(self) -> str:
        return f"{self.section} {self.text}".strip()


@dataclass
class Citation:
    n: int
    doc_id: int
    source: str
    section: str
    score: float
    snippet: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ReviewResult:
    verdict: str                     # pass | needs_human | reject | no_answer
    reasons: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.verdict in {"pass", "no_answer"}

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Answer:
    question: str
    answer: str
    citations: list[Citation] = field(default_factory=list)
    verdict: str = "pass"
    provider: str = "mock"
    usage: dict[str, int] = field(default_factory=dict)
    latency_ms: float = 0.0
    trace: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["citations"] = [c.to_dict() for c in self.citations]
        return data
