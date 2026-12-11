from pathlib import Path

from docintel.config import Settings
from docintel.etl.pipeline import IngestPipeline
from docintel.store import Store

LONG_MD = """# 单证审核

## 必备单证

合同、发票、装箱单、提运单需齐全，金额与件数必须一致。

## 复核要求

初审与复核两级留痕，联系电话 13858745058，邮箱 a.b@example.com。
"""

CSV = """差错类型,处理方式
金额不一致,出具差异说明后重报
数量不一致,以提运单为准更正
"""


def _seed(settings: Settings) -> None:
    d = settings.sample_dir
    (d / "规范.md").write_text(LONG_MD, encoding="utf-8")
    (d / "差错.csv").write_text(CSV, encoding="utf-8")
    (d / "规范_副本.md").write_text(LONG_MD, encoding="utf-8")
    (d / "短.txt").write_text("临时笔记，内容很短。", encoding="utf-8")


def test_pipeline_end_to_end(settings: Settings):
    _seed(settings)
    pipeline = IngestPipeline(settings)
    report = pipeline.run(clear=True)

    assert report["scanned"] == 4
    assert report["docs"] == 3                     # 副本被 sha1 判重拦截
    assert report["chunks"] > 0
    assert report["pii_masked"] >= 2
    assert [s["source"] for s in report["skipped"]] == ["规范_副本.md"]
    assert report["by_rule"]["duplicate"] == 1
    assert report["by_rule"]["too_short"] >= 1      # 短.txt（CSV 清洗后也可能低于下限）

    # 质量报告落盘
    assert (settings.out_dir / "ingest_report.json").exists()

    # 库里有文档、分块与向量
    stats = Store(settings.db_path).stats()
    assert stats["documents"] == 3
    assert stats["chunks"] == report["chunks"]
    assert stats["vectors"] == report["chunks"]

    # 索引可直接检索
    hits = pipeline.index.search("金额不一致怎么处理", top_k=2)
    assert hits and "差异说明" in hits[0][0].text


def test_pipeline_is_idempotent_when_cleared(settings: Settings):
    _seed(settings)
    first = IngestPipeline(settings).run(clear=True)
    second = IngestPipeline(settings).run(clear=True)
    assert first["docs"] == second["docs"]
    assert first["chunks"] == second["chunks"]


def test_load_index_from_existing_db(settings: Settings):
    _seed(settings)
    IngestPipeline(settings).run(clear=True)
    pipeline = IngestPipeline(settings)
    index = pipeline.load_index()
    assert index.size > 0
    assert index.search("提运单", top_k=1)
