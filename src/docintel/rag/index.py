"""混合检索：BM25（词频/逆文档频率）+ 词袋哈希向量余弦。

为什么是"混合"而不是纯向量：
- 单靠向量（尤其是哈希词袋）对专有名词、编号、数字不敏感；
- 单靠 BM25 又抓不住同义改写；
- 两者归一化后加权（默认 0.65 / 0.35），在自带评测集上 recall@3 更高，
  权重也留在配置里，换数据可以直接扫参。

这里刻意**没有**引入预训练 embedding 模型：要的是可离线、可复现、零依赖。
需要语义向量时，只需实现 embed() 并替换 HybridIndex 的向量来源。
"""
from __future__ import annotations

import hashlib
import math
from collections import Counter
from typing import Iterable, Sequence

from ..models import Chunk
from .tokenize import tokenize

K1 = 1.5
B = 0.75


def _bucket(token: str, dim: int) -> int:
    return int(hashlib.md5(token.encode("utf-8")).hexdigest()[:8], 16) % dim


class HybridIndex:
    def __init__(self, dim: int = 256, bm25_weight: float = 0.65) -> None:
        self.dim = dim
        self.bm25_weight = bm25_weight
        self.chunks: list[Chunk] = []
        self._tf: list[Counter[str]] = []
        self._dl: list[int] = []
        self._avgdl: float = 0.0
        self._idf: dict[str, float] = {}
        self._vecs: list[list[float]] = []

    # ---------- 构建 ----------
    def build(self, chunks: Sequence[Chunk], vectors: dict[str, list[float]] | None = None) -> "HybridIndex":
        self.chunks = list(chunks)
        self._tf = []
        self._dl = []
        for chunk in self.chunks:
            toks = tokenize(chunk.index_text)
            self._tf.append(Counter(toks))
            self._dl.append(len(toks))

        n = len(self.chunks)
        self._avgdl = (sum(self._dl) / n) if n else 0.0

        df: Counter[str] = Counter()
        for tf in self._tf:
            df.update(tf.keys())
        self._idf = {
            token: math.log(1 + (n - freq + 0.5) / (freq + 0.5))
            for token, freq in df.items()
        }

        if vectors and all(c.chunk_id in vectors for c in self.chunks):
            self._vecs = [vectors[c.chunk_id] for c in self.chunks]
        else:
            self._vecs = [self._vectorize(tf) for tf in self._tf]
        return self

    def _vectorize(self, tf: Counter[str]) -> list[float]:
        vec = [0.0] * self.dim
        for token, freq in tf.items():
            vec[_bucket(token, self.dim)] += (1 + math.log(freq)) * self._idf.get(token, 0.0)
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def export_vectors(self) -> dict[str, list[float]]:
        return {c.chunk_id: v for c, v in zip(self.chunks, self._vecs)}

    # ---------- 打分 ----------
    def _bm25(self, query_tokens: Iterable[str], i: int) -> float:
        tf = self._tf[i]
        dl = self._dl[i] or 1
        score = 0.0
        for token in query_tokens:
            freq = tf.get(token, 0)
            if not freq:
                continue
            idf = self._idf.get(token, 0.0)
            score += idf * (freq * (K1 + 1)) / (freq + K1 * (1 - B + B * dl / (self._avgdl or 1)))
        return score

    def _cosine(self, query_tokens: Sequence[str], i: int) -> float:
        q_vec = [0.0] * self.dim
        for token in query_tokens:
            q_vec[_bucket(token, self.dim)] += self._idf.get(token, 0.0)
        norm = math.sqrt(sum(v * v for v in q_vec)) or 1.0
        vec = self._vecs[i]
        return sum(a * b for a, b in zip(q_vec, vec)) / norm

    def search(self, query: str, top_k: int = 4) -> list[tuple[Chunk, float]]:
        query_tokens = tokenize(query)
        if not query_tokens or not self.chunks:
            return []

        bm25 = [self._bm25(query_tokens, i) for i in range(len(self.chunks))]
        bm_max = max(bm25) or 1.0

        scored: list[tuple[int, float]] = []
        for i, raw in enumerate(bm25):
            bm = raw / bm_max
            cos = max(self._cosine(query_tokens, i), 0.0)
            score = self.bm25_weight * bm + (1 - self.bm25_weight) * cos
            if score > 0:
                scored.append((i, score))

        scored.sort(key=lambda x: (-x[1], x[0]))
        return [(self.chunks[i], round(s, 4)) for i, s in scored[:top_k]]

    @property
    def size(self) -> int:
        return len(self.chunks)
