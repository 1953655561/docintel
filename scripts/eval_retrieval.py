"""检索评测脚本（CI 门禁用）。

    python scripts/eval_retrieval.py --gate 0.8

退出码：0 达标，1 未达标。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from docintel.config import PROJECT_ROOT, Settings   # noqa: E402
from docintel.etl.pipeline import IngestPipeline     # noqa: E402
from docintel.evaluation import run_eval, to_markdown  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gate", type=float, default=0.0, help="recall@3 门禁，如 0.8")
    parser.add_argument("--reuse", action="store_true", help="复用已有库，不重新入库")
    args = parser.parse_args()

    settings = Settings.load()
    pipeline = IngestPipeline(settings)
    if args.reuse:
        index = pipeline.load_index()
    else:
        pipeline.run(clear=True)
        index = pipeline.index

    report = run_eval(index, PROJECT_ROOT / "data/eval/questions.json")
    print(to_markdown(report))
    out = settings.out_dir / "eval_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n明细已写入：{out}")

    if args.gate:
        recall3 = report["recall"]["@3"]
        ok = recall3 >= args.gate
        print(f"门禁 recall@3 {recall3:.2%} {'≥' if ok else '<'} {args.gate:.0%} → {'PASS' if ok else 'FAIL'}")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
