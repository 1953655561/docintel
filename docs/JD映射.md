# 岗位能力映射（投递前自查用，不进简历）

两条画像各 10 条能力，逐条给出：**在本项目哪里实现、怎么验证、面试怎么讲**。

---

## 画像 A：大模型应用开发（LLM / RAG / Agent）

| # | 能力要求 | 实现位置 | 怎么验证 | 面试口径 |
| --- | --- | --- | --- | --- |
| A1 | RAG 知识库搭建 | `rag/index.py`、`etl/chunker.py` | `python -m docintel ask "..."` 看 citations | 讲清"分块→索引→召回→拼证据"四步，以及 overlap 为什么必要 |
| A2 | 检索策略与效果 | `rag/index.py`（BM25+余弦加权） | `python -m docintel eval` | 讲 0.65/0.35 的来历：BM25 抓专名与编号，向量抓改写；权重可扫参 |
| A3 | Agent 编排 | `agent/orchestrator.py` | `--trace` 看步骤 | 讲"检索→生成→复核→收紧重试"的闭环，以及为什么重试只给一次 |
| A4 | 工具调用 / MCP | `agent/tools.py`、`GET /tools` | `python -m docintel tools` | 讲 manifest 三字段（name/description/input_schema）与统一 call 入口 |
| A5 | Prompt 工程 | `llm/prompts.py` | 看 `SYSTEM_PROMPT` 与 `STRICT_SUFFIX` | 讲两条硬约束：只能依据资料、每句标引用；以及拒答话术 |
| A6 | 多模型接入 | `llm/openai_compat.py` | 配 `.env` 切 provider | 讲只依赖 urllib、超时重试、4xx 不重试的原因 |
| A7 | 降级与稳定性 | `llm/base.py::get_llm`、`orchestrator._complete` | 断网 / 不配 Key 跑 demo | 讲"缺 Key 降 mock、调用失败降 mock"，保证链路不断 |
| A8 | 效果评测 | `evaluation.py` | `eval --gate 0.8` | 讲 recall@k 与 MRR 的区别，以及为什么评测集要口语化 |
| A9 | 幻觉治理 | `agent/reviewer.py` | `pytest tests/test_agent.py` | 讲四条复核规则，重点是"数字在原文找不到就拦" |
| A10 | 工程化交付 | `api/app.py`、`docker/`、CI | `pytest`、`docker compose up` | 讲 33 条测试按层拆、CI 跑 3.11/3.12、报告作 artifact |

**这条画像上的短板（要主动说）**：没用过 LangChain / LlamaIndex，链路是自研的；没做过 LLM 微调；没有流式输出与前端。

---

## 画像 B：Python 数据工程 / 后端（ETL、数据处理）

| # | 能力要求 | 实现位置 | 怎么验证 | 面试口径 |
| --- | --- | --- | --- | --- |
| B1 | 数据处理框架设计 | `etl/pipeline.py` | `python -m docintel ingest` | 讲四段式（抽取/清洗/校验/分块）为什么这么切 |
| B2 | 多格式解析 | `etl/extractors.py` | 看 7 个样例覆盖 5 种格式 | 讲 CSV 的 BOM 坑、JSON 扁平化、pdf/xlsx 可选依赖 |
| B3 | 数据清洗 | `etl/cleaners.py` | `pytest tests/test_cleaners.py` | 讲顺序：先归一才能识别噪声行，最后才脱敏 |
| B4 | 数据质量校验 | `etl/validators.py` | 看报告里 `by_rule` | 讲 error/warn 分级：重复与空文阻断，过短与乱码只告警 |
| B5 | 敏感数据脱敏 | `etl/cleaners.py::mask_pii` | 样例里 6 处被掩码 | 讲保留首尾、中间星号，以及为什么要在去重哈希之前做 |
| B6 | 结构化入库 | `store.py` | `python -m docintel stats` | 讲四张表关系、向量用 BLOB 存、为什么不用向量库 |
| B7 | 可复用组件与 CLI | `cli.py`（6 子命令） | `python -m docintel --help` | 讲 CLI 是给运维和排障用的，不是给演示用的 |
| B8 | 单元测试 | `tests/`（33 条） | `pytest -q` | 讲按层拆测试，管道测试用 tmp 目录且断言幂等 |
| B9 | 文档能力 | `README.md` + `docs/` | 四份文档 | 讲"报告即交付物"：ingest_report.json 能直接给业务看 |
| B10 | 容器化与 CI | `docker/`、`.github/workflows/ci.yml` | `docker compose up` | 讲健康检查、volume 挂载、门禁卡在 CI 里 |

**这条画像上的短板（要主动说）**：没有并发/多线程/多进程/协程实践；没接触过 S3 对象存储与 FFmpeg 视频处理；没做过分布式与 K8s。

---

## 两条画像的交汇点（最值得讲的一段）

> "RAG 答不准，八成不是模型的问题，是上游数据的问题。"

项目里能当场演示这条因果：

1. `关务单证审核规范_副本.md` 与正本内容一致 → sha1 判重 → 入库前被拦；
2. 如果放进去，检索会同时召回两份内容相同、来源不同的分块，模型可能引用"副本"，人工核对时找不到出处；
3. 拦掉之后，`/ask` 的引用只指向正本，`citations` 里的 source 可直接定位文件。

这段讲完，面试官会明白你做的不是"调 API 的 demo"，而是有数据治理意识的系统。

---

## 三分钟能演示完的最短路径

```bash
python scripts/demo.py                 # 入库 + 3 个问题 + 评测，约 3 秒
python -m docintel ask "批量导出多少条需要二次审批" --trace   # 看执行轨迹
python -m docintel eval --gate 0.8     # 门禁通过
```

如果要展示 API：

```bash
python -m docintel serve --port 8000
# 浏览器打开 http://127.0.0.1:8000/docs，现场点 /ask
```
