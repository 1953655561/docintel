"""ETL：抽取 → 清洗 → 校验 → 分块。"""
from .pipeline import IngestPipeline, run_ingest

__all__ = ["IngestPipeline", "run_ingest"]
