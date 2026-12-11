"""命令行入口：ingest / ask / eval / stats / tools / serve。

用法（项目根目录下）：
    set PYTHONPATH=src            # Windows
    export PYTHONPATH=src         # macOS / Linux
    python -m docintel ingest
    python -m docintel ask "报关单缺少哪些要素会被退单"
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent import tools
from .agent.orchestrator import Orchestrator
from .config import PROJECT_ROOT, Settings
from .etl.pipeline import IngestPipeline
from .evaluation import run_eval, to_markdown
from .llm.base import get_llm
from .store import Store


def _cmd_ingest(args: argparse.Namespace) -> int:
    settings = Settings.load()
    pipeline = IngestPipeline(settings)
    report = pipeline.run(clear=not args.keep)
    print(json.dumps({k: v for k, v in report.items() if k != "issues"}, ensure_ascii=False, indent=2))
    print(f"\n质量报告：{settings.out_dir / 'ingest_report.json'}")
    return 0


def _build_orchestrator(settings: Settings) -> tuple[Orchestrator, Store, object]:
    store = Store(settings.db_path)
    store.init()
    pipeline = IngestPipeline(settings, store)
    index = pipeline.load_index()
    llm = get_llm(settings)
    return Orchestrator(index, llm, top_k=settings.top_k), store, index


def _cmd_ask(args: argparse.Namespace) -> int:
    settings = Settings.load()
    orch, _, _ = _build_orchestrator(settings)
    answer = orch.ask(args.question, top_k=args.top_k)
    print(f"\n问题：{answer.question}")
    print(f"结论：{answer.answer}")
    print(f"判定：{answer.verdict}    模型：{answer.provider}    耗时：{answer.latency_ms} ms")
    if answer.citations:
        print("\n引用：")
        for c in answer.citations:
            print(f"  [{c.n}] {c.source} / {c.section}  score={c.score}")
            print(f"      {c.snippet[:80]}")
    if args.trace:
        print("\n轨迹：")
        for step in answer.trace:
            print(f"  - {step}")
    return 0


def _cmd_eval(args: argparse.Namespace) -> int:
    settings = Settings.load()
    _, _, index = _build_orchestrator(settings)
    report = run_eval(index, PROJECT_ROOT / "data/eval/questions.json")
    (settings.out_dir / "eval_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(to_markdown(report))
    if args.gate:
        threshold = args.gate
        recall3 = report.get("recall", {}).get("@3", 0)
        ok = recall3 >= threshold
        print(f"\n门禁：recall@3={recall3:.2%} 阈值={threshold:.0%} → {'PASS' if ok else 'FAIL'}")
        return 0 if ok else 1
    return 0


def _cmd_stats(_: argparse.Namespace) -> int:
    settings = Settings.load()
    store = Store(settings.db_path)
    store.init()
    print(json.dumps(store.stats(), ensure_ascii=False, indent=2))
    return 0


def _cmd_tools(_: argparse.Namespace) -> int:
    print(json.dumps({"tools": tools.manifest()}, ensure_ascii=False, indent=2))
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    try:
        import uvicorn
    except ImportError:
        print("需要安装 API 依赖：pip install fastapi uvicorn[standard]", file=sys.stderr)
        return 1
    uvicorn.run("docintel.api.app:app", host=args.host, port=args.port, reload=args.reload)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="docintel", description="企业文档智能问答与数据管道平台")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ingest = sub.add_parser("ingest", help="入库 data/samples 下的文档")
    p_ingest.add_argument("--keep", action="store_true", help="保留已有数据（默认先清空）")
    p_ingest.set_defaults(func=_cmd_ingest)

    p_ask = sub.add_parser("ask", help="提一个问题")
    p_ask.add_argument("question")
    p_ask.add_argument("--top-k", type=int, default=None)
    p_ask.add_argument("--trace", action="store_true", help="打印执行轨迹")
    p_ask.set_defaults(func=_cmd_ask)

    p_eval = sub.add_parser("eval", help="跑检索评测")
    p_eval.add_argument("--gate", type=float, default=0.0, help="recall@3 门禁阈值，如 0.8")
    p_eval.set_defaults(func=_cmd_eval)

    p_stats = sub.add_parser("stats", help="知识库统计")
    p_stats.set_defaults(func=_cmd_stats)

    p_tools = sub.add_parser("tools", help="导出工具清单（MCP 风格 manifest）")
    p_tools.set_defaults(func=_cmd_tools)

    p_serve = sub.add_parser("serve", help="启动 HTTP 服务")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument("--reload", action="store_true")
    p_serve.set_defaults(func=_cmd_serve)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
