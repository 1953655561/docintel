# 接口说明

Base URL：`http://127.0.0.1:8000`　启动：`python -m docintel serve --port 8000`
交互式文档：`/docs`（FastAPI 自带 Swagger）

---

## GET /

返回服务名、版本与端点清单。

```json
{"name":"docintel","version":"0.1.0","endpoints":["/health","/stats","/ingest","/ask","/eval","/tools"]}
```

## GET /health

```json
{"status":"ok","documents":6,"chunks":13,"llm":"mock"}
```

`status` 为 `empty` 时表示知识库为空，需要先 `/ingest`。

## GET /stats

```json
{
  "documents": 6,
  "chunks": 13,
  "vectors": 13,
  "by_ext": {".md": 3, ".csv": 1, ".json": 1, ".txt": 2},
  "last_ingest": {"started_at": "2026-12-11T16:17:53+08:00", "ok_files": 6, "chunks": 13}
}
```

## POST /ingest

请求体（可选）：

```json
{"clear": true}
```

响应为完整质量报告（同 `data/out/ingest_report.json`）：

```json
{
  "scanned": 7,
  "docs": 6,
  "chunks": 13,
  "pii_masked": 6,
  "skipped": [{"source":"关务单证审核规范_副本.md","reason":"内容与已入库文档重复（sha1 相同）"}],
  "by_rule": {"too_short": 1, "duplicate": 1},
  "errors": 1,
  "warnings": 1,
  "duration_ms": 115.79
}
```

## POST /ask

请求：

```json
{"question": "装箱单和提运单件数对不上，听谁的", "top_k": 4}
```

响应：

```json
{
  "question": "装箱单和提运单件数对不上，听谁的",
  "answer": "根据资料：- 数量不一致:装箱单件数与提运单件数不符[1]；3. 装箱单:件数、毛重、净重、体积需与提运单一致[2]。",
  "verdict": "pass",
  "provider": "mock",
  "usage": {"input_tokens": 210, "output_tokens": 32},
  "latency_ms": 1.91,
  "citations": [
    {"n":1,"doc_id":1,"source":"关务单证审核规范.md","section":"三、常见退单原因","score":0.7555,"snippet":"- 申报要素缺失..."}
  ],
  "trace": ["retrieve: 命中 4 条（top_k=4）", "review: pass"]
}
```

`verdict` 取值：

| 值 | 含义 | 调用方该怎么处理 |
| --- | --- | --- |
| `pass` | 复核通过 | 直接展示 |
| `no_answer` | 资料不足，模型明确拒答 | 提示"未收录"，可引导转人工 |
| `needs_human` | 缺引用 / 数字未落地 / 过短 | 展示但标注"待核实" |
| `reject` | 引用编号越界 | 不展示答案，只展示原文证据 |

`question` 长度限制 2–500，`top_k` 限制 1–10，越界返回 422。

## GET /tools

```json
{"tools":[
  {"name":"retrieve","description":"按关键词/语义混合检索文档分块，返回带来源与分数的证据","input_schema":{...}},
  {"name":"stats","description":"返回当前知识库规模..."},
  {"name":"lookup","description":"按来源文件名筛选分块..."}
]}
```

## POST /eval

无请求体。跑 `data/eval/questions.json`，落盘 `data/out/eval_report.json`。

```json
{"questions":8,"recall":{"@1":0.875,"@3":1.0,"@5":1.0},"mrr":0.938,"missed":[],"detail_size":8}
```

---

## curl 速查

```bash
# 入库
curl -X POST http://127.0.0.1:8000/ingest -H "Content-Type: application/json" -d '{"clear":true}'

# 提问
curl -X POST http://127.0.0.1:8000/ask -H "Content-Type: application/json" \
     -d '{"question":"批量导出多少条需要二次审批","top_k":3}'

# 统计 / 评测 / 工具
curl http://127.0.0.1:8000/stats
curl -X POST http://127.0.0.1:8000/eval
curl http://127.0.0.1:8000/tools
```
