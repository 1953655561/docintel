"""入库管道：把目录下的文件变成可检索的知识块。

一次 run 的产物有三样：
1. SQLite 里的 documents / chunks / vectors；
2. data/out/ingest_report.json（质量报告，可当交付物）；
3. 内存里的 HybridIndex（供 API 直接用）。
"""
from __future__ import annotations

import json
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import Settings
from ..models import Chunk, Issue, RawDoc
from ..rag.index import HybridIndex
from ..store import Store
from . import cleaners, extractors, validators
from .chunker import chunk_document


class IngestPipeline:
    def __init__(self, settings: Settings, store: Store | None = None) -> None:
        self.settings = settings
        self.store = store or Store(settings.db_path)
        self.index: HybridIndex | None = None

    def run(self, clear: bool = True, rebuild_index: bool = True) -> dict[str, Any]:
        started = time.perf_counter()
        s = self.settings
        s.ensure_dirs()
        self.store.init()
        if clear:
            self.store.clear()

        files = extractors.discover(s.sample_dir)
        skipped: list[dict[str, str]] = []
        issues: list[Issue] = []
        seen_sha1: set[str] = set()
        masked_total = 0
        docs = 0
        all_chunks: list[Chunk] = []

        for path in files:
            doc, skip = extractors.extract(path, s.sample_dir)
            if doc is None:
                skipped.append({"source": path.name, "reason": skip or "未知原因"})
                continue

            cleaned, masked = cleaners.clean(doc.text)
            masked_total += masked
            doc = RawDoc(source=doc.source, text=cleaned, ext=doc.ext, sha1=cleaners.sha1_of(cleaned))

            found = validators.validate(doc, seen_sha1)
            issues.extend(found)
            if validators.has_blocking(found):
                skipped.append({
                    "source": doc.source,
                    "reason": "；".join(i.message for i in found if i.level == "error"),
                })
                continue

            seen_sha1.add(doc.sha1)
            doc_id = self.store.insert_document(doc)
            chunks = chunk_document(
                doc.text, doc_id=doc_id, source=doc.source,
                default_section=Path(doc.source).stem,
                size=s.chunk_size, overlap=s.chunk_overlap,
            )
            self.store.insert_chunks(chunks)
            all_chunks.extend(chunks)
            docs += 1

        if rebuild_index:
            self.index = HybridIndex(dim=s.vector_dim, bm25_weight=s.bm25_weight).build(all_chunks)
            self.store.save_vectors(self.index.export_vectors())

        by_rule = Counter(i.rule for i in issues)
        report: dict[str, Any] = {
            "started_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "scanned": len(files),
            "ok_files": docs,
            "docs": docs,
            "chunks": len(all_chunks),
            "skipped": skipped,
            "issues": [i.to_dict() for i in issues],
            "by_rule": dict(by_rule),
            "pii_masked": masked_total,
            "errors": sum(1 for i in issues if i.level == "error"),
            "warnings": sum(1 for i in issues if i.level == "warn"),
        }
        self.store.save_run(report)
        (s.out_dir / "ingest_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return report

    def load_index(self) -> HybridIndex:
        """从库里重建索引（服务启动 / 已有数据时用）。"""
        chunks = self.store.load_chunks()
        vectors = self.store.load_vectors()
        self.index = HybridIndex(dim=self.settings.vector_dim,
                                 bm25_weight=self.settings.bm25_weight).build(chunks, vectors)
        return self.index


def run_ingest(settings: Settings | None = None, clear: bool = True) -> dict[str, Any]:
    s = settings or Settings.load()
    return IngestPipeline(s).run(clear=clear)
