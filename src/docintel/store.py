"""SQLite 持久化层：文档 / 分块 / 向量 / 入库批次。

为什么用 SQLite 而不是向量数据库：
1. 这个规模（几千块）单机 SQLite 足够，省掉一个服务依赖；
2. 向量表结构自己建，换 embedding provider 只是重算一列，不锁死生态；
3. 评测要可复现 —— 同一份 db 重跑，指标不变。
"""
from __future__ import annotations

import json
import sqlite3
from array import array
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .models import Chunk, RawDoc

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    source     TEXT NOT NULL UNIQUE,
    ext        TEXT NOT NULL,
    chars      INTEGER NOT NULL,
    sha1       TEXT NOT NULL,
    meta       TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chunks (
    id      TEXT PRIMARY KEY,
    doc_id  INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    seq     INTEGER NOT NULL,
    section TEXT NOT NULL DEFAULT '',
    text    TEXT NOT NULL,
    source  TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS vectors (
    chunk_id TEXT PRIMARY KEY,
    dim      INTEGER NOT NULL,
    vec      BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS ingest_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  TEXT NOT NULL,
    duration_ms REAL NOT NULL,
    ok_files    INTEGER NOT NULL,
    docs        INTEGER NOT NULL,
    chunks      INTEGER NOT NULL,
    report      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(doc_id);
"""


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


class Store:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    # ---------- 基础 ----------
    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def init(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    def clear(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA)
            for table in ("vectors", "chunks", "documents", "ingest_runs"):
                conn.execute(f"DELETE FROM {table}")

    # ---------- 写入 ----------
    def insert_document(self, doc: RawDoc) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                "INSERT INTO documents (source, ext, chars, sha1, meta, created_at)"
                " VALUES (?,?,?,?,?,?)",
                (doc.source, doc.ext, doc.chars, doc.sha1, json.dumps(doc.meta, ensure_ascii=False), _now()),
            )
            return int(cur.lastrowid)

    def insert_chunks(self, chunks: Iterable[Chunk]) -> int:
        rows = [(c.chunk_id, c.doc_id, c.seq, c.section, c.text, c.source) for c in chunks]
        if not rows:
            return 0
        with self.connect() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO chunks (id, doc_id, seq, section, text, source)"
                " VALUES (?,?,?,?,?,?)",
                rows,
            )
        return len(rows)

    def save_vectors(self, vectors: dict[str, list[float]]) -> int:
        rows = [(cid, len(vec), array("f", vec).tobytes()) for cid, vec in vectors.items()]
        if not rows:
            return 0
        with self.connect() as conn:
            conn.executemany("INSERT OR REPLACE INTO vectors (chunk_id, dim, vec) VALUES (?,?,?)", rows)
        return len(rows)

    def save_run(self, report: dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO ingest_runs (started_at, duration_ms, ok_files, docs, chunks, report)"
                " VALUES (?,?,?,?,?,?)",
                (
                    _now(),
                    float(report.get("duration_ms", 0)),
                    int(report.get("ok_files", 0)),
                    int(report.get("docs", 0)),
                    int(report.get("chunks", 0)),
                    json.dumps(report, ensure_ascii=False),
                ),
            )

    # ---------- 读取 ----------
    def load_chunks(self) -> list[Chunk]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id, doc_id, seq, section, text, source FROM chunks ORDER BY doc_id, seq"
            ).fetchall()
        return [
            Chunk(doc_id=r["doc_id"], seq=r["seq"], text=r["text"], section=r["section"],
                  source=r["source"], chunk_id=r["id"])
            for r in rows
        ]

    def load_vectors(self) -> dict[str, list[float]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT chunk_id, vec FROM vectors").fetchall()
        out: dict[str, list[float]] = {}
        for r in rows:
            arr = array("f")
            arr.frombytes(r["vec"])
            out[r["chunk_id"]] = arr.tolist()
        return out

    def stats(self) -> dict[str, Any]:
        with self.connect() as conn:
            docs = conn.execute("SELECT COUNT(*) c FROM documents").fetchone()["c"]
            chunks = conn.execute("SELECT COUNT(*) c FROM chunks").fetchone()["c"]
            vectors = conn.execute("SELECT COUNT(*) c FROM vectors").fetchone()["c"]
            last = conn.execute(
                "SELECT started_at, ok_files, chunks FROM ingest_runs ORDER BY id DESC LIMIT 1"
            ).fetchone()
            by_ext = conn.execute(
                "SELECT ext, COUNT(*) c FROM documents GROUP BY ext ORDER BY c DESC"
            ).fetchall()
        return {
            "documents": docs,
            "chunks": chunks,
            "vectors": vectors,
            "by_ext": {r["ext"]: r["c"] for r in by_ext},
            "last_ingest": dict(last) if last else None,
        }
