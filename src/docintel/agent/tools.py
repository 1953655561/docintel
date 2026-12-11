"""Agent 工具注册：按 MCP 的思路声明工具清单，供外部（模型或前端）调用。

这里不接真正的 MCP server，只做三件事：
1. 一份可导出的 manifest（name / description / 入参 schema）；
2. 统一的 call 入口与错误封装；
3. 工具实现只依赖索引和库，不碰 LLM —— 便于单测。
"""
from __future__ import annotations

from typing import Any, Callable

from ..models import Chunk
from ..rag.index import HybridIndex
from ..store import Store

MANIFEST: list[dict[str, Any]] = [
    {
        "name": "retrieve",
        "description": "按关键词/语义混合检索文档分块，返回带来源与分数的证据",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "top_k": {"type": "integer", "default": 4},
            },
            "required": ["query"],
        },
    },
    {
        "name": "stats",
        "description": "返回当前知识库规模：文档数、分块数、向量数、各格式分布",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "lookup",
        "description": "按来源文件名筛选分块，用于核对某一篇文档被如何切分",
        "input_schema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
]


def _retrieve(index: HybridIndex, query: str, top_k: int = 4) -> list[dict[str, Any]]:
    return [
        {
            "chunk_id": c.chunk_id,
            "source": c.source,
            "section": c.section,
            "score": score,
            "text": c.text[:200],
        }
        for c, score in index.search(query, top_k=top_k)
    ]


def _lookup(index: HybridIndex, source: str) -> list[dict[str, Any]]:
    hits: list[Chunk] = [c for c in index.chunks if source in c.source]
    return [
        {"chunk_id": c.chunk_id, "seq": c.seq, "section": c.section, "chars": len(c.text)}
        for c in hits
    ]


def call_tool(name: str, index: HybridIndex, store: Store, **kwargs: Any) -> Any:
    if name == "retrieve":
        return _retrieve(index, kwargs["query"], int(kwargs.get("top_k", 4)))
    if name == "stats":
        return store.stats()
    if name == "lookup":
        return _lookup(index, kwargs["source"])
    raise KeyError(f"未注册的工具：{name}")


def manifest() -> list[dict[str, Any]]:
    return MANIFEST


def registry() -> dict[str, Callable[..., Any]]:
    return {"retrieve": _retrieve, "stats": lambda index, store, **_: store.stats(),
            "lookup": _lookup}
