# docintel · 企业文档智能问答与数据管道平台

一个可运行的小型系统：**上游做数据治理，下游做检索问答**。

```
非结构化文档 → 抽取 → 清洗/脱敏 → 质量校验 → 分块 → 入库(向量表)
                                                      ↓
用户提问 → 混合检索(BM25 + 词袋向量) → 提示词组装 → LLM → 复核 Agent → 带引用的答案
```

做这个项目的出发点很实际：**大部分"RAG 答不准"的问题不在模型，而在上游数据**。切分碎了、重复文档没去、页码页眉混进正文、敏感字段没脱、没人测过召回——这些都会让下游无论换什么模型都答不好。所以这里把两件事放在一个工程里：数据管道负责"喂干净"，检索问答负责"答得准、可追溯"。

---

## 一、面向的两类岗位画像

项目按两条常见 JD 的能力要求设计，一份代码同时可展示两种能力。

### 画像 A：大模型应用开发（LLM / RAG / Agent）

| 岗位核心要求 | 本项目对应实现 | 可展示证据 |
| --- | --- | --- |
| RAG 知识库搭建 | 混合检索 + 分块 + 引用回溯 | `src/docintel/rag/index.py`、`/ask` 返回 citations |
| Agent 编排 | 检索 → 生成 → 复核 → 收紧重试 | `src/docintel/agent/orchestrator.py` |
| Prompt 工程 | 强制引用、无法回答即拒答、严格模式 | `src/docintel/llm/prompts.py` |
| 多模型接入与降级 | OpenAI 兼容适配器 + 离线 mock 兜底 | `src/docintel/llm/` |
| 效果评测 | recall@1/3/5 + MRR，8 题评测集 | `python -m docintel eval` |
| 工程化交付 | FastAPI、Docker、CI、pytest 33 条 | `api/app.py`、`.github/workflows/ci.yml` |

### 画像 B：Python 数据工程 / 后端（ETL、数据处理）

| 岗位核心要求 | 本项目对应实现 | 可展示证据 |
| --- | --- | --- |
| 数据清洗与处理框架 | 抽取/清洗/校验/分块四段可插拔 | `src/docintel/etl/` |
| 多格式解析 | md / txt / csv / json 内置，pdf / xlsx 可选 | `etl/extractors.py` |
| 数据质量校验 | 5 条规则、error 阻断 / warn 放行 | `etl/validators.py` |
| 敏感数据脱敏 | 手机号、邮箱、身份证掩码 | `etl/cleaners.py` |
| 数据入库与统计 | SQLite 四张表 + 规模统计 | `store.py`、`/stats` |
| 可复用工具与文档 | CLI 6 个子命令 + 工具清单 + 四份文档 | `cli.py`、`docs/` |

> 两条画像的交汇点：**数据质量决定回答质量**。项目里能直接看到这条因果——把重复文档拦在入库前（`_副本.md` 被 sha1 判重跳过），检索结果里就不会出现两份互相打架的原文。

---

## 二、快速开始

要求 Python 3.11+。核心链路零第三方依赖，FastAPI 只用于 HTTP 层。

```bash
# 1) 安装（只需 API 与测试依赖）
pip install -e ".[api,dev]"

# 2) 一键演示：入库 → 三个问题 → 检索评测
python scripts/demo.py

# 3) 起服务
python -m docintel serve --port 8000
# 打开 http://127.0.0.1:8000/docs 看接口
```

不安装也能跑（脚本自己处理路径）：

```bash
python scripts/demo.py
python scripts/eval_retrieval.py --gate 0.8
```

Windows 用 `set PYTHONPATH=src` 代替 `export`，或直接用上面的脚本方式。

---

## 三、跑起来能看到什么（真实输出）

### 1. 入库质量报告

```
入库完成：扫描 7 个文件，入库 6 篇，切分 13 块，脱敏 6 处，耗时 115 ms
  跳过 关务单证审核规范_副本.md：内容与已入库文档重复（sha1 相同）
  质量规则命中：{'too_short': 1, 'duplicate': 1}
```

7 个样例文件里，1 个重复文件被拦下、1 个过短文件被标记。完整报告落在 `data/out/ingest_report.json`。

### 2. 带引用的问答

```
问：给外部看的资料里手机号怎么处理
答：根据资料：脱敏对象包括手机号、邮箱、身份证号、银行账号四类[1]；手机号保留前三位与后四位,中间四位以星号替代[1]。
   判定=pass  模型=mock  耗时=1.91ms  引用=4 条
   [1] 数据安全与脱敏指引.md / 一、脱敏范围  score=0.761
```

`判定=pass` 表示复核通过；`needs_human` 表示回答缺引用或数字在原文里找不到，需要人看一眼。

### 3. 检索评测

| 指标 | 值 |
| --- | --- |
| 题目数 | 8 |
| recall@1 | 87.50% |
| recall@3 | 100.00% |
| recall@5 | 100.00% |
| MRR | 0.938 |

**recall@1 不是 100%，这是有意保留的**：评测集里有口语化提问（"一次导出上万条数据要走什么流程"），而原文写的是"超过 1000 条"，词面对不上，该题排到第 2。这正是纯词法检索的边界，也是接 embedding 模型的动机。把评测集做成"关键词字面命中"，指标会好看但没有意义。

---

## 四、架构

```mermaid
flowchart LR
    A[data/samples<br/>md txt csv json] --> B[extractors<br/>抽取]
    B --> C[cleaners<br/>归一/去噪/脱敏]
    C --> D[validators<br/>质量校验]
    D -->|error| X[跳过并记录]
    D -->|ok| E[chunker<br/>按节切块]
    E --> F[(SQLite<br/>docs/chunks/vectors)]
    F --> G[HybridIndex<br/>BM25 + 词袋余弦]
    Q[问题] --> G
    G --> H[prompts<br/>证据编号]
    H --> I[LLM<br/>OpenAI 兼容 / mock]
    I --> J[reviewer<br/>引用+数字校验]
    J -->|needs_human| I2[收紧提示词重试一次]
    J --> K[Answer<br/>答案+引用+verdict]
```

分层原则：**ETL 不认识 LLM，检索不认识 HTTP，复核不认识存储**。每一层都能单独测，`tests/` 里也是按层拆的。

---

## 五、目录结构

```
docintel/
├── src/docintel/
│   ├── config.py           配置（环境变量 > .env > 默认值）
│   ├── models.py           RawDoc / Chunk / Answer 等数据结构
│   ├── store.py            SQLite 持久化（4 张表）
│   ├── evaluation.py       recall@k + MRR
│   ├── etl/
│   │   ├── extractors.py   多格式抽取（pdf/xlsx 可选）
│   │   ├── cleaners.py     全角归一 / 去噪 / PII 脱敏
│   │   ├── validators.py   质量规则（error 阻断、warn 放行）
│   │   ├── chunker.py      按标题分节 + 段落累积 + overlap
│   │   └── pipeline.py     串起整条管道，产出质量报告
│   ├── rag/
│   │   ├── tokenize.py     英文按词 / 中文单字+二字
│   │   └── index.py        BM25 + 词袋向量混合检索
│   ├── llm/
│   │   ├── base.py         LLM 协议与工厂
│   │   ├── openai_compat.py OpenAI 兼容（DeepSeek/Qwen/GPT）
│   │   ├── mock.py         离线确定性模型
│   │   └── prompts.py      提示词模板（含严格模式）
│   ├── agent/
│   │   ├── orchestrator.py 检索→生成→复核→重试
│   │   ├── reviewer.py     四条复核规则
│   │   └── tools.py        MCP 风格工具清单
│   ├── api/app.py          FastAPI 六个接口
│   └── cli.py              ingest/ask/eval/stats/tools/serve
├── data/
│   ├── samples/            7 个样例（含 1 个重复、1 个过短）
│   ├── eval/questions.json 8 题评测集（含口语化提问）
│   └── out/                质量报告、评测报告、db
├── tests/                  33 条测试，按层拆分
├── scripts/                demo.py、eval_retrieval.py
├── docker/                 Dockerfile + compose
├── docs/                   岗位映射、架构、演示、接口
└── pyproject.toml
```

---

## 六、关键设计取舍

**1. 为什么自研混合检索，而不是直接上向量库**
规模只有几千块，单机 SQLite 够用；更重要的是评测要可复现——换 embedding 版本指标就漂。现在 BM25 与词袋向量按 0.65/0.35 加权，权重在配置里，换数据可以直接扫参。代价是语义泛化弱，这就是 recall@1 那 12.5% 的来源。

**2. 为什么保留一个 mock 模型**
不是为了"假装有模型"，而是：CI 不依赖外网和 Key；输出确定，测试能断言；它本身是检索质量的探针——答案只由命中的原文句子拼成，答不好说明检索没召回，而不是模型在编。

**3. 为什么要有复核 Agent**
LLM 最危险的失败不是答错，是**答得像对的**。复核只做四件事：有没有引用、引用编号是否越界、答案里的数字在原文中是否存在、回答是否过短。不过就收紧提示词重试一次，仍不过就标 `needs_human` 交给人工，而不是硬着头皮返回。

**4. 为什么质量门禁放在入库前**
脏数据一旦入库，下游再准也是错的。所以 `duplicate` 和 `empty_text` 是 error 直接阻断，`too_short`/`mojibake` 是 warn 放行但进报告——由人决定补不补。

---

## 七、接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health` | 服务与知识库状态 |
| GET | `/stats` | 文档/分块/向量数、格式分布、最近一次入库 |
| POST | `/ingest` | 入库 `data/samples`，返回质量报告 |
| POST | `/ask` | 提问，返回答案 + 引用 + verdict |
| GET | `/tools` | 工具清单（MCP 风格 manifest） |
| POST | `/eval` | 跑检索评测，落盘 `eval_report.json` |

```bash
curl -X POST http://127.0.0.1:8000/ingest -H "Content-Type: application/json" -d '{"clear":true}'
curl -X POST http://127.0.0.1:8000/ask -H "Content-Type: application/json" \
     -d '{"question":"装箱单和提运单件数对不上，听谁的","top_k":4}'
```

详见 [docs/API.md](docs/API.md)。

---

## 八、测试与门禁

```bash
pytest -q                      # 33 passed
python -m docintel eval --gate 0.8
```

- 33 条测试按层覆盖：清洗、分块、校验、检索排序、复核规则、编排链路、API、管道幂等
- CI 跑 Python 3.11 / 3.12 两个版本，测试 + 入库 + `recall@3 ≥ 80%` 门禁，报告作为 artifact 上传

---

## 九、部署

```bash
docker compose -f docker/docker-compose.yml up --build
```

容器内默认 `DOCINTEL_LLM_PROVIDER=mock`，不配 Key 也能起；要接真模型，在 `.env` 里填 `DOCINTEL_LLM_PROVIDER=openai`、`DOCINTEL_LLM_API_KEY`、`DOCINTEL_LLM_MODEL` 即可（DeepSeek / Qwen / GPT 都走同一套兼容接口）。

---

## 十、局限与下一步

诚实列出来，避免被追问时说不清：

1. **检索是词法的**，没有语义 embedding。同义改写、数字换单位（"上万条" vs "1000 条"）会掉召回。下一步：接 bge/m3e 之类的中文 embedding，索引层已经留了 `embed()` 扩展位。
2. **mock 不是真模型**，它只做抽取式拼接，不会推理。它的价值是让链路可测、可复现。
3. **单机单进程**，没有并发控制、流式输出、多租户与权限。规模上去了要换 Postgres + 真正的向量索引。
4. **样例数据是构造的**，不是真实业务库；脱敏规则也只覆盖三类证件号。
5. **没有前端**，只有 FastAPI 自带的 `/docs`。

---

## 十一、这份代码想说明什么

- 能把一个模糊需求拆成**可分层、可测试、可交付**的模块，而不是一个 500 行的脚本；
- 知道 LLM 应用真正的风险在**幻觉与不可追溯**，所以设计了引用与复核，而不是把模型输出直接返回；
- 知道数据工程的价值在**上游拦截**，所以质量门禁放在入库前，并产出可读的报告；
- 也知道自己的边界在哪，指标不做假，缺口写在文档里。

如果只用一句话概括：**这是一个"数据干净、回答可查、指标可复现"的 RAG 最小闭环。**
