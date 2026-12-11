"""HTTP 层：FastAPI 暴露入库、问答、评测、工具清单。

约定：
- 启动时只从库里重建索引，不自动入库（避免服务启动时产生副作用）；
- /ask 永远返回 200，能否交付看 verdict 字段（pass / needs_human / no_answer）；
- /eval 直接跑评测集，CI 里用它做召回门禁。
"""
from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field

from .. import __version__
from ..agent import tools
from ..agent.orchestrator import Orchestrator
from ..config import PROJECT_ROOT, Settings
from ..etl.pipeline import IngestPipeline
from ..evaluation import run_eval
from ..llm.base import get_llm
from ..store import Store

STATE: dict[str, Any] = {}


def _wire(settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or Settings.load()
    settings.ensure_dirs()
    pipeline = IngestPipeline(settings)
    pipeline.store.init()
    index = pipeline.load_index()
    llm = get_llm(settings)
    STATE.update({
        "settings": settings,
        "store": pipeline.store,
        "pipeline": pipeline,
        "index": index,
        "llm": llm,
        "orchestrator": Orchestrator(index, llm, top_k=settings.top_k),
    })
    return STATE


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not STATE:
        _wire()
    yield


app = FastAPI(title="docintel", version=__version__, lifespan=lifespan)


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    top_k: int | None = Field(default=None, ge=1, le=10)


class IngestRequest(BaseModel):
    clear: bool = True


@app.get("/")
def root() -> dict[str, Any]:
    return {
        "name": "docintel",
        "version": __version__,
        "endpoints": ["/health", "/stats", "/ingest", "/ask", "/eval", "/tools"],
    }


@app.get("/health")
def health() -> dict[str, Any]:
    if not STATE:
        _wire()
    stats = STATE["store"].stats()
    return {
        "status": "ok" if stats["chunks"] else "empty",
        "documents": stats["documents"],
        "chunks": stats["chunks"],
        "llm": getattr(STATE["llm"], "name", "unknown"),
    }


@app.get("/stats")
def stats() -> dict[str, Any]:
    if not STATE:
        _wire()
    return STATE["store"].stats()


@app.post("/ingest")
def ingest(req: IngestRequest | None = None) -> dict[str, Any]:
    if not STATE:
        _wire()
    report = STATE["pipeline"].run(clear=(req.clear if req else True))
    index = STATE["pipeline"].index
    STATE["index"] = index
    STATE["orchestrator"] = Orchestrator(index, STATE["llm"], top_k=STATE["settings"].top_k)
    return report


@app.post("/ask")
def ask(req: AskRequest) -> dict[str, Any]:
    if not STATE:
        _wire()
    if STATE["index"].size == 0:
        return {"question": req.question, "answer": "知识库为空，请先调用 /ingest。",
                "verdict": "no_answer", "citations": []}
    return STATE["orchestrator"].ask(req.question, top_k=req.top_k).to_dict()


@app.get("/tools")
def tool_manifest() -> dict[str, Any]:
    return {"tools": tools.manifest()}


@app.post("/eval")
def evaluate() -> dict[str, Any]:
    if not STATE:
        _wire()
    path = PROJECT_ROOT / "data/eval/questions.json"
    if not Path(path).exists():
        return {"error": "缺少评测集 data/eval/questions.json"}
    report = run_eval(STATE["index"], path)
    out = STATE["settings"].out_dir / "eval_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return {k: v for k, v in report.items() if k != "detail"} | {"detail_size": len(report.get("detail", []))}
