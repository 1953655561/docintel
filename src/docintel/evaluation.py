"""检索评测：recall@k + MRR。

判定口径：检索结果的前 k 条里，只要有任一条同时满足
- 命中期望关键词（expect_keywords 之一），或
- 命中期望来源（expect_source）
即算该题命中。这样既惩罚"召回了但不对题"，也不依赖人工标注分块 id。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .rag.index import HybridIndex


def _hit(chunks: list[str], sources: list[str], keywords: list[str], source: str) -> bool:
    if source and any(source == s for s in sources):
        return True
    return any(kw in text for kw in keywords for text in chunks)


def run_eval(index: HybridIndex, path: Path, ks: tuple[int, ...] = (1, 3, 5)) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    questions = data.get("questions", [])
    if not questions:
        return {"questions": 0, "error": "评测集为空"}

    max_k = max(ks)
    detail: list[dict[str, Any]] = []
    hits = {k: 0 for k in ks}
    rr_sum = 0.0

    for item in questions:
        q = item["q"]
        keywords = item.get("expect_keywords", [])
        expect_source = item.get("expect_source", "")
        results = index.search(q, top_k=max_k)
        texts = [c.text for c, _ in results]
        sources = [c.source for c, _ in results]

        first_rank = None
        for rank, (chunk, score) in enumerate(results, start=1):
            if _hit([chunk.text], [chunk.source], keywords, expect_source):
                first_rank = rank
                break

        for k in ks:
            if first_rank is not None and first_rank <= k:
                hits[k] += 1
        if first_rank:
            rr_sum += 1.0 / first_rank

        detail.append({
            "q": q,
            "first_hit_rank": first_rank,
            "top1": {"source": sources[0] if sources else "", "score": results[0][1] if results else 0},
            "hit_keywords": keywords,
            "texts": [t[:60] for t in texts],
        })

    total = len(questions)
    return {
        "questions": total,
        "recall": {f"@{k}": round(hits[k] / total, 4) for k in ks},
        "mrr": round(rr_sum / total, 4),
        "missed": [d["q"] for d in detail if d["first_hit_rank"] is None],
        "detail": detail,
    }


def to_markdown(report: dict[str, Any]) -> str:
    lines = [
        "| 指标 | 值 |",
        "| --- | --- |",
        f"| 题目数 | {report['questions']} |",
    ]
    for k, v in report.get("recall", {}).items():
        lines.append(f"| recall{k} | {v:.2%} |")
    lines.append(f"| MRR | {report.get('mrr', 0):.3f} |")
    if report.get("missed"):
        lines.append("")
        lines.append("未命中：" + "；".join(report["missed"]))
    return "\n".join(lines)
