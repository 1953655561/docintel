"""一键演示：入库 → 提问 → 评测。

    python scripts/demo.py
    python scripts/demo.py --question "装箱单和提运单件数对不上听谁的"

不需要安装包，脚本自己把 src 加进 sys.path；也不需要 API Key。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from docintel.agent.orchestrator import Orchestrator          # noqa: E402
from docintel.config import PROJECT_ROOT, Settings            # noqa: E402
from docintel.etl.pipeline import IngestPipeline              # noqa: E402
from docintel.evaluation import run_eval, to_markdown         # noqa: E402
from docintel.llm.base import get_llm                         # noqa: E402

DEFAULT_QUESTIONS = [
    "装箱单和提运单件数对不上，听谁的",
    "给外部看的资料里手机号怎么处理",
    "批量导出多少条需要二次审批",
]


def line(char: str = "─", width: int = 72) -> None:
    print(char * width)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--question", action="append", help="可重复指定，覆盖默认问题")
    args = parser.parse_args()

    settings = Settings.load()
    print(f"项目根目录：{PROJECT_ROOT}")
    print(f"数据库：{settings.db_path}")
    line()

    pipeline = IngestPipeline(settings)
    report = pipeline.run(clear=True)
    print(f"入库完成：扫描 {report['scanned']} 个文件，入库 {report['docs']} 篇，"
          f"切分 {report['chunks']} 块，脱敏 {report['pii_masked']} 处，"
          f"耗时 {report['duration_ms']} ms")
    if report["skipped"]:
        for item in report["skipped"]:
            print(f"  跳过 {item['source']}：{item['reason']}")
    if report["by_rule"]:
        print(f"  质量规则命中：{report['by_rule']}")
    line()

    llm = get_llm(settings)
    orch = Orchestrator(pipeline.index, llm, top_k=settings.top_k)
    for question in (args.question or DEFAULT_QUESTIONS):
        answer = orch.ask(question)
        print(f"问：{question}")
        print(f"答：{answer.answer}")
        print(f"   判定={answer.verdict}  模型={answer.provider}  "
              f"耗时={answer.latency_ms}ms  引用={len(answer.citations)} 条")
        for c in answer.citations[:2]:
            print(f"   [{c.n}] {c.source} / {c.section}  score={c.score}")
        line()

    eval_report = run_eval(pipeline.index, PROJECT_ROOT / "data/eval/questions.json")
    print(to_markdown(eval_report))
    (settings.out_dir / "eval_report.json").write_text(
        json.dumps(eval_report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\n评测明细：{settings.out_dir / 'eval_report.json'}")
    print(f"质量报告：{settings.out_dir / 'ingest_report.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
