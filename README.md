# 知课问答（KnowCourse QA）

> 面向指导教师审阅的项目说明。本文档依据当前仓库的代码与配置整理，以系统架构为中心，说明模块划分、依赖关系、数据流、设计取舍与复现方式。
> 项目前身为教学项目；文中对“沿用”“改造”“本次新增”的贡献边界作了显式标注，未确认信息以“待补充”标注。

## 1. 项目简介

知课问答是一个面向学科课程的智能问答系统。系统以课程资料与 FAQ 题库为知识来源，提供两类互补的回答路径：

1. **标准问题快速通道**：基于 MySQL、Redis 与 BM25 的精确/近似匹配，命中阈值后直接返回标准答案；
2. **开放问题检索增强生成**：基于 Milvus 混合检索、BGE-Reranker 重排与 LLM 的 RAG 流程，面向长尾与开放式问题。

系统支持按学科来源过滤、多轮会话历史、REST 与 WebSocket 访问，以及流式输出。当前实现以中文课程资料为主要对象，主要技术栈为 Python 3.11、FastAPI、MySQL、Redis、Milvus、BGE 系列模型与 OpenAI 兼容 LLM 接口。

项目前身为教学演示项目。当前仓库在其基础上完成了课程化命名、模块整理、可复现脚本、配置与密钥分层、意图模型降级等二次开发；核心检索与生成方法沿用教学原型或公开方案，详见第 5 节。

### 1.1 技术栈

| 类别 | 选型 | 用途 |
|---|---|---|
| 语言/运行时 | Python 3.11 | 后端与脚本 |
| Web/API | FastAPI、Uvicorn、WebSocket | REST 与流式接口 |
| 关系数据库 | MySQL 8、PyMySQL | FAQ 题库、会话历史 |
| 缓存 | Redis | 问题缓存、答案缓存 |
| 向量数据库 | Milvus 2.4、pymilvus 2.5.4 | 稠密/稀疏向量存储与混合检索 |
| 嵌入模型 | BGE-M3（`milvus-model`） | dense + sparse 向量编码 |
| 重排模型 | BGE-Reranker-Large（`sentence-transformers`） | 候选父块重排 |
| 意图分类 | BERT（`transformers`） | 通用知识 / 专业咨询二分类 |
| 关键词检索 | `rank_bm25`、`jieba` | BM25 与中文分词 |
| LLM | OpenAI 兼容接口，当前配置为 `deepseek-chat` | 答案生成、策略选择、HyDE/子查询/回溯 |
| 部署 | Docker Compose | etcd、MinIO、Milvus、Redis |
| 前端 | 原生 HTML/CSS/JavaScript | 单页问答界面 |

## 2. 架构总览

### 2.1 分层架构

系统采用五层结构。分层目标是将“协议与交互”“业务流程编排”“检索与生成算法”“数据接入与预处理”“基础设施”分离，使各层可以独立替换或扩展。

| 层次 | 组成 | 主要职责 | 对外依赖 |
|---|---|---|---|
| 表现层 | `static/index.html` | 会话管理、学科过滤、消息渲染、流式展示 | HTTP / WebSocket |
| 接口层 | `app.py` | REST/WebSocket 路由、问候语短路、静态文件服务、CORS | 应用编排层 |
| 应用编排层 | `new_main.py` | 统一问答入口、MySQL/RAG 路由、会话历史读写、流式 token 转发 | 检索层、基础设施层 |
| 检索与生成层 | `mysql_qa/`、`rag_qa/core/` | BM25 精确问答、向量检索、重排、意图分类、检索策略选择、Prompt 构造、LLM 调用 | 模型、数据库 |
| 数据处理层 | `rag_qa/edu_document_loaders/`、`rag_qa/edu_text_spliter/`、`rag_qa/core/document_processor.py`、`scripts/ingest.py` | 多格式文档加载、OCR、父子块切分、向量写入 | 检索层、Milvus |
| 基础设施层 | MySQL、Redis、Milvus、etcd、MinIO、模型文件、Docker Compose | 数据持久化、缓存、向量索引、运行环境 | — |
| 配置与运行支撑 | `base/`、`config.ini`、`.env`、`requirements.txt`、`scripts/` | 配置加载、日志、依赖安装、初始化与训练脚本 | 各层 |

系统的核心结构特征是**双通道问答**与**分层 RAG**：

- 双通道：BM25 快路径与 RAG 慢路径由应用编排层统一调度；BM25 命中时直接返回，未命中时进入 RAG。
- 分层 RAG：意图分类、检索策略选择、混合检索、重排、Prompt 构造、LLM 生成分属不同模块，便于替换单个环节而不影响其他部分。

### 2.2 核心模块职责

| 模块 | 关键文件 | 职责 |
|---|---|---|
| API 服务 | `app.py` | 定义 `/api/query`、`/api/stream`、`/api/history`、`/api/sources`、`/health`；处理问候语；挂载静态页面 |
| 问答编排 | `new_main.py` | `IntegratedQASystem`：初始化 MySQL/Redis/BM25/VectorStore/RAGSystem；执行 BM25→RAG 路由；维护 `conversations` 表；流式输出 |
| 配置与日志 | `base/config.py`、`base/logger.py` | 读取 `config.ini` 与 `.env`；提供数据库、Milvus、模型、检索参数；统一日志 |
| FAQ 存储 | `mysql_qa/db/mysql_client.py` | MySQL 连接、`jpkb` 表读取、答案查询 |
| 缓存 | `mysql_qa/cache/redis_client.py` | 问题列表、分词结果、答案缓存 |
| BM25 检索 | `mysql_qa/retrieval/bm25_search.py`、`mysql_qa/utils/preprocess.py` | 中文分词、BM25 打分、Softmax 归一化、阈值判断 |
| 向量存储 | `rag_qa/core/vector_store.py` | BGE-M3 编码；Milvus collection 创建/加载；dense+sparse 混合检索；父块去重；Reranker 重排；写入 Milvus |
| RAG 主流程 | `rag_qa/core/new_rag_system.py` | 意图分类、检索策略选择、检索结果合并、Prompt 构造、LLM 流式生成 |
| 意图分类 | `rag_qa/core/query_classifier.py` | 加载 BERT 二分类模型；模型缺失时降级为“专业咨询” |
| 策略选择 | `rag_qa/core/strategy_selector.py` | 调用 LLM 选择直接检索/HyDE/子查询/回溯策略；失败时回退到直接检索 |
| Prompt | `rag_qa/core/prompts.py` | RAG、HyDE、子查询、回溯模板 |
| 文档处理 | `rag_qa/core/document_processor.py` | 按扩展名选择加载器；父块/子块切分；写入元数据 |
| 文档加载 | `rag_qa/edu_document_loaders/` | PDF、DOCX、PPTX、图片 OCR；Markdown/TXT 加载 |
| 文本切分 | `rag_qa/edu_text_spliter/` | 中文递归切分；可选的语义切分 |
| 前端 | `static/index.html` | 会话创建、学科过滤、REST/WebSocket 调用、Markdown 渲染 |
| 初始化脚本 | `scripts/download_models.py`、`scripts/init_mysql.py`、`scripts/init_milvus.py`、`scripts/ingest.py`、`scripts/train_intent.py` | 模型下载、数据库初始化、灌库、意图模型训练 |

## 3. 目录结构与模块说明

### 3.1 目录树

```text
KnowCourseQA/
├─ app.py                         # FastAPI / WebSocket 接口
├─ new_main.py                    # IntegratedQASystem：双通道路由与会话编排
├─ base/
│  ├─ config.py                   # 配置加载（.env > 环境变量 > config.ini）
│  └─ logger.py                   # 日志初始化
├─ mysql_qa/
│  ├─ db/mysql_client.py          # MySQL 连接与 FAQ 查询
│  ├─ cache/redis_client.py       # Redis 缓存
│  ├─ retrieval/bm25_search.py    # BM25 检索与阈值判断
│  └─ utils/preprocess.py         # 中文分词预处理
├─ rag_qa/
│  ├─ core/
│  │  ├─ vector_store.py          # BGE-M3 编码、Milvus 混合检索、Reranker
│  │  ├─ new_rag_system.py        # RAG 主流程
│  │  ├─ query_classifier.py      # BERT 意图分类
│  │  ├─ strategy_selector.py     # 检索策略选择
│  │  ├─ prompts.py               # Prompt 模板
│  │  └─ document_processor.py    # 文档加载与父子块切分
│  ├─ edu_document_loaders/       # PDF/DOCX/PPTX/图片 OCR 加载器
│  ├─ edu_text_spliter/           # 中文切分与可选语义切分
│  ├─ classify_data/              # 意图分类训练数据（可提交）
│  ├─ rag_assesment/              # RAGAS 评估脚本与样例数据（辅助）
│  ├─ models/                     # 模型目录（不入库，脚本下载）
│  └─ data/                       # 课程资料（不入库，自行放置）
├─ static/
│  └─ index.html                  # 单页前端
├─ docker/
│  └─ milvus_redis/
│     └─ docker-compose.yml       # etcd / MinIO / Milvus / Redis
├─ scripts/
│  ├─ download_models.py          # 下载 BGE-M3、Reranker、BERT 底座
│  ├─ init_mysql.py               # 建库建表并导入 FAQ CSV
│  ├─ init_milvus.py              # 创建 Milvus 数据库
│  ├─ ingest.py                   # 文档切块并写入 Milvus
│  └─ train_intent.py             # 训练 BERT 意图分类模型
├─ config.example.ini             # 配置模板
├─ .env.example                   # 密钥与环境变量模板
├─ requirements.txt
├─ README.md
└─ legacy/                        # 教学/旧实现归档（本地保留，不入库）
```

说明：

- `rag_qa/models/`、`rag_qa/data/`、`mysql_qa/data/` 属于运行资产，不进入版本库。
- `rag_qa/core/bert_query_classifier/` 中的配置与分词器文件可提交，模型权重 `model.safetensors` 不提交。
- `legacy/` 存放旧版 `rag_system.py`、`document_loader.py`、`rag_main.py`、教学 Demo 等，不参与运行链路。

### 3.2 关键文件说明

| 文件 | 说明 |
|---|---|
| `app.py` | 系统入口。`/api/query` 为非流式接口，只覆盖 BM25 快路径；需要 RAG 时返回“请使用 WebSocket”的提示。`/api/stream` 负责完整问答与流式输出。 |
| `new_main.py` | `IntegratedQASystem` 是业务编排中心：先查 BM25，未命中再调用 RAG；会话历史写入 `conversations` 表，最近 5 轮注入 Prompt。 |
| `base/config.py` | 统一配置入口。敏感项优先级为 `.env` > 系统环境变量 > `config.ini`；其余参数从 `config.ini` 读取。项目根目录与日志路径按相对路径解析。 |
| `mysql_qa/retrieval/bm25_search.py` | 先查 Redis 缓存；未命中则用 BM25 打分并做 Softmax 归一化，阈值默认 0.85。 |
| `rag_qa/core/vector_store.py` | Milvus collection schema 包含 `id/text/dense_vector/sparse_vector/parent_id/parent_content/source/timestamp`；dense 使用 IVF_FLAT/IP，sparse 使用 SPARSE_INVERTED_INDEX/IP；混合检索后按父块去重并重排。 |
| `rag_qa/core/new_rag_system.py` | 负责意图分类后的 RAG 分支、检索策略执行、上下文拼接、历史拼接、Prompt 截断与 LLM 流式调用。 |
| `rag_qa/core/query_classifier.py` | BERT 二分类；模型缺失或加载失败时记录告警并默认按“专业咨询”处理，保证服务可启动。 |
| `rag_qa/core/strategy_selector.py` | 通过 LLM 选择检索策略；调用失败时回退到“直接检索”。 |
| `rag_qa/core/document_processor.py` | 按扩展名路由到不同 loader；父块/子块默认大小 1200/300，重叠 50。 |
| `scripts/ingest.py` | 替代旧 `rag_main.py` 的灌库入口；目录名 `<source>_data` 决定写入 Milvus 的 `source` 字段。 |
| `scripts/train_intent.py` | 意图分类训练入口；默认 1954 条训练样本、98 条验证样本，3 epochs，batch 16，学习率 2e-5，max_length 128，seed 42。 |
| `docker/milvus_redis/docker-compose.yml` | 启动 etcd、MinIO、Milvus、Redis；MinIO 宿主机端口为 9002/9003，可按环境调整。 |

## 4. 模块依赖与数据流

### 4.1 依赖关系

```text
static/index.html
        │ HTTP / WebSocket
        ▼
app.py
        ▼
new_main.py ───────────────► base/config.py, base/logger.py
   │
   ├──► mysql_qa.MySQLClient
   ├──► mysql_qa.RedisClient
   ├──► mysql_qa.BM25Search
   │
   └──► rag_qa.RAGSystem
            ├──► rag_qa.QueryClassifier（BERT）
            ├──► rag_qa.StrategySelector（LLM）
            ├──► rag_qa.RAGPrompts
            └──► rag_qa.VectorStore
                     ├──► BGE-M3（dense + sparse）
                     ├──► Milvus Hybrid Search
                     └──► BGE-Reranker-Large

scripts/* ────────────────► base, mysql_qa, rag_qa（离线初始化/灌库/训练）
```

依赖方向基本为自上而下：接口层依赖应用编排层，应用编排层依赖检索层，检索层依赖模型与数据库；数据处理层由离线脚本调用，不进入在线请求路径。

### 4.2 在线问答数据流

1. 客户端通过 `POST /api/query` 或 `WS /api/stream` 发送问题；`app.py` 首先检查问候语模板，命中则直接返回。
2. WebSocket 路径进入 `IntegratedQASystem.query`，从 MySQL `conversations` 表读取当前会话最近 5 轮历史。
3. **BM25 快路径**：`BM25Search.search` 先查 Redis 答案缓存；未命中则对问题分词并计算 BM25 分数，Softmax 归一化后取最高分。若最高分 ≥ 0.85，则从 MySQL 读取标准答案并返回。
4. 若 BM25 未命中，进入 **RAG 路径**：
   - `QueryClassifier` 判断“通用知识/专业咨询”。通用知识直接将上下文置空，交给 LLM；专业咨询进入检索。
   - `StrategySelector` 调用 LLM 选择“直接检索 / HyDE / 子查询 / 回溯”之一；调用失败时回退到直接检索。
   - `VectorStore.hybrid_search_with_rerank` 使用 BGE-M3 编码查询；Milvus 同时执行 dense 与 sparse 检索，`WeightedRanker(1.0, 0.7)` 融合；对命中子块按父块去重，再用 BGE-Reranker 重排，取 `candidate_m` 个父块。
   - `RAGPrompts` 拼接上下文、历史与问题；LLM 以流式方式生成答案。
5. 回答完成后，WebSocket 路径把本轮问答写入 MySQL，并保留最近 5 轮；token 通过 WebSocket 逐段返回前端。

需要说明的边界：REST `/api/query` 只覆盖 BM25 快路径，需要 RAG 时返回“请使用 WebSocket 接口获取流式响应”；因此完整的 RAG 与会话历史更新由 WebSocket 路径承担。

### 4.3 离线灌库数据流

1. `scripts/ingest.py` 读取目录（默认 `rag_qa/data/ai_data`）。
2. `document_processor` 按扩展名选择加载器：PDF/DOCX/PPTX/图片走 OCR，Markdown/TXT 走文本加载器。
3. 使用父块/子块切分器生成层级块；子块携带 `parent_id`、`parent_content`、`source`、`timestamp` 等元数据。
4. BGE-M3 对子块编码；`VectorStore.add_documents` 以文本 MD5 作为主键执行 upsert。
5. 前端按学科过滤时，`source_filter` 被转换为 Milvus 过滤表达式 `source == '...'`，与写入时的目录名约定一致。

### 4.4 数据存储

| 存储 | 关键结构 | 用途 |
|---|---|---|
| MySQL `jpkb` | `id, subject_name, question, answer` | FAQ 题库 |
| MySQL `conversations` | `id, session_id, question, answer, timestamp` | 多轮会话历史 |
| Redis | `qa_original_questions`、`qa_tokenized_questions`、`answer:<query>` | 问题列表、分词结果、答案缓存 |
| Milvus `course.courserag_0421` | `id, text, dense_vector, sparse_vector, parent_id, parent_content, source, timestamp` | 课程文档向量索引 |
| 本地文件 | `rag_qa/models/`、`rag_qa/data/`、`mysql_qa/data/` | 模型与课程数据，不入库 |

## 5. 原创性说明

### 5.1 贡献边界

本项目的前身是教学项目。BM25、BGE-M3、BGE-Reranker、BERT、Milvus Hybrid Search、HyDE、子查询、回溯检索等均为教学原型已有实现或公开方法。本文**不将这些方法本身作为原创算法贡献**。

本文所称“本人工作”限定在系统级架构、模块重组与工程实现层面，分为三类：

- **A 类（沿用）**：教学原型或公开方法已有实现，不计入原创性；
- **B 类（改造）**：在原型基础上重新划分模块、配置化、课程化改造；
- **C 类（新增）**：为满足可复现、可部署、可维护目标新增的实现。

> 说明：本节按当前仓库代码整理。若某条 B/C 类工作在原型中已经完整存在，应降级为 A 类；提交论文或答辩材料前，请作者按实际贡献复核。标注“待确认”的条目不得直接作为原创性声明。

### 5.2 A 类：沿用教学原型或公开方法

1. BM25 + Redis 的 FAQ 检索与缓存；
2. BGE-M3 dense/sparse 混合检索与 BGE-Reranker 重排；
3. BERT 意图分类（通用知识/专业咨询）；
4. LLM 驱动的检索策略选择（直接/HyDE/子查询/回溯）；
5. 父块/子块切分与 `source` 元数据过滤；
6. PDF/DOCX/PPTX/图片 OCR 加载器；
7. FastAPI + WebSocket 流式接口与会话历史的基本思路。

### 5.3 B/C 类：本人主导的改造与新增（可在代码中定位）

1. **双通道问答的统一编排与配置化**（`new_main.py`）
   - 将 BM25 快路径、RAG 慢路径、会话历史、流式输出整合到 `IntegratedQASystem` 一个入口；
   - BM25 阈值、检索参数、模型路径由配置驱动；
   - 与“所有问题统一走 RAG/LLM”的常见方案相比，标准问题可直接返回，降低延迟与 token 成本。
   - 归属说明：原型已有 BM25→RAG 回退思路；本人完成统一编排、配置化与会话/流式整合。若原型已完整实现，应归为 B 类。

2. **检索链路的分层解耦**（`rag_qa/core/vector_store.py`、`new_rag_system.py`）
   - 将“意图分类、策略选择、向量检索、重排、Prompt 构造、LLM 生成”拆为独立模块；
   - 替换单个环节（如更换嵌入模型或重排模型）不需要改动应用编排层；
   - 与单体式 RAG 脚本相比，模块边界更清晰，便于对比实验与消融。
   - 归属说明：模块划分属于 B 类改造；具体划分方式待作者确认。

3. **意图模型缺失时的降级策略**（`rag_qa/core/query_classifier.py`）
   - 本地 BERT 权重缺失或加载失败时，记录告警并默认按“专业咨询”处理，使服务仍可启动；
   - 与直接抛出异常、导致应用启动失败的做法相比，降低了部署门槛；
   - 该降级逻辑为本次新增实现（C 类）。

4. **可复现的脚本化管线**（`scripts/`）
   - 将模型下载、MySQL 初始化、Milvus 初始化、文档灌库、意图模型训练拆分为独立脚本；
   - 替代原项目中散落在各文件 `__main__` 和 `rag_main.py` 的入口；
   - 与“手工改代码后运行”的方式相比，复现步骤更明确，便于教师或评审者按步骤验证。
   - 该管线为本次整理与新增实现（C 类为主）。

5. **配置与密钥分层**（`base/config.py`、`.env.example`、`.gitignore`）
   - 敏感项优先级明确为 `.env` > 系统环境变量 > `config.ini`；其余参数从 `config.ini` 读取；
   - 仓库只提交模板，不提交真实密钥；模型、课程数据、运行数据通过 `.gitignore` 与代码分离；
   - 与将 API Key 直接写入配置并提交的常见做法相比，降低了密钥泄露风险。
   - 该配置方案为本次新增实现（C 类）。

6. **训练脚本适配与参数化**（`scripts/train_intent.py`）
   - 使用 `DataCollatorWithPadding` 动态填充，避免固定 padding；
   - 适配当前 `transformers 4.51` 的 `Trainer` 接口，不依赖已移除的 `Trainer(tokenizer=...)` 参数；
   - 训练/验证/输出路径、epoch、batch、学习率均通过命令行参数配置；
   - 与原型中硬编码路径、固定参数的训练脚本相比，复现性更好。
   - 该脚本为本次新增实现（C 类）。

7. **运行资产边界与旧代码归档**（`.gitignore`、`legacy/`）
   - 明确区分“代码”“模型”“课程数据”“运行数据”“旧教学 Demo”；
   - 旧实现与演示代码移入 `legacy/`，不参与运行链路，也不进入版本库；
   - 与将所有文件混在同一目录的做法相比，仓库边界更清晰。
   - 该整理为本次新增实现（C 类）。

### 5.4 与常见方案的区别

- 相对于“端到端 LLM”：本系统保留 BM25 快路径，标准问题不消耗 LLM token；同时保留可追溯的 FAQ 标准答案。
- 相对于“单一稠密向量检索”：本系统使用 dense+sparse 混合检索并叠加 Reranker，提高中文术语与长文档的召回与排序质量。
- 相对于“单体 RAG 脚本”：本系统将意图、策略、检索、重排、生成拆分，便于定位问题与做对比实验。
- 相对于“硬编码配置与密钥”：本系统将配置、密钥、模型、数据分层管理，便于复现与安全审查。

需要再次说明：上述差异主要是**系统集成与工程权衡**，不构成检索算法或生成算法层面的原创性。若课程评价强调算法创新，本项目应定位为系统集成与工程实践；若强调完整系统实现与可复现性，则 5.3 节可作为主要工作量说明。

## 6. 设计动机与取舍

| 架构决策 | 设计动机 | 替代方案 | 主要取舍 |
|---|---|---|---|
| MySQL + Redis + Milvus 分工 | 分别适配关系数据、缓存与向量检索 | 单一数据库同时承担三类数据 | 运维复杂度上升；需要维护三套服务 |
| BM25 + RAG 双通道 | 标准问题低延迟、低成本；开放问题覆盖长尾 | 全部问题统一走 RAG/LLM | 需要阈值调参；FAQ 与 RAG 知识可能重复维护 |
| dense + sparse 混合检索 | 中文术语、专有名词与语义匹配兼顾 | 仅 dense 或仅 sparse | 检索与融合参数增多；Milvus 资源开销上升 |
| 父块/子块切分 | 子块提高检索精度，父块保留上下文完整性 | 固定长度单层切分 | 索引体积增大；父子映射逻辑更复杂 |
| BERT 意图分类 + LLM 策略选择 | 意图分类成本低；策略选择可适应不同问法 | 全部由 LLM 判断意图与策略 | 依赖标注数据；存在领域偏移；策略选择多一次 LLM 调用 |
| FastAPI + WebSocket | 原生支持异步与流式输出，便于前端逐 token 展示 | 纯 REST 轮询或一次性返回 | 连接状态管理、错误处理更复杂 |
| 意图模型缺失降级 | 降低首次部署门槛，避免服务无法启动 | 缺少权重时直接报错 | 降级后意图路由不准确，需要日志提示 |
| 脚本化初始化/灌库/训练 | 复现步骤明确，减少手工改代码 | 在各模块 `__main__` 中直接运行 | 入口增多；需要维护脚本与配置的一致性 |
| 配置与密钥分层 | 防止密钥进入版本库，便于环境切换 | 全部写入 `config.ini` | 配置来源增多，需要明确优先级 |
| 会话历史保留 5 轮 | 控制 Prompt 长度与 token 成本 | 保留全部历史或不做历史 | 长对话可能丢失早期上下文 |

## 7. 运行与复现方式

### 7.1 环境要求

- Python 3.11
- MySQL 8（默认 `localhost:3307`）
- Docker + Docker Compose（etcd、MinIO、Milvus、Redis）
- 内存建议 8GB 以上；磁盘预留 10GB 以上（模型约 5GB）
- 本机 CPU 环境实测：应用启动约 15–18 秒，进程常驻内存约 2.3GB（具体硬件配置待补充）

### 7.2 安装依赖

```powershell
cd "D:\PyCharm 2026.1\KnowCourseQA"
python -m venv .venv
.venv\Scripts\Activate.ps1

# pymilvus 2.5.x 仍依赖 pkg_resources，setuptools 81+ 已移除
pip install "setuptools<81"
pip install -r requirements.txt
```

若 `import torch` 失败，按 CPU/GPU 版本单独安装，例如 CPU：

```powershell
pip install torch --index-url https://download.pytorch.org/whl/cpu
```

### 7.3 配置

```powershell
copy config.example.ini config.ini
copy .env.example .env
```

编辑 `.env`：

```env
DASHSCOPE_API_KEY=<your-key>
MYSQL_PASSWORD=<your-password>
```

敏感项（`DASHSCOPE_API_KEY`、`MYSQL_PASSWORD`）优先级：`.env` > 系统环境变量 > `config.ini`；其他参数从 `config.ini` 读取。
`config.ini` 与 `.env` 均被 `.gitignore` 忽略，不应提交。

`[app] valid_sources` 控制前端学科下拉与 Milvus 过滤条件，必须与灌库目录 `<source>_data` 的命名一致；修改后需重启服务。

### 7.4 下载模型

```powershell
# 国内网络建议使用镜像
python scripts/download_models.py --mirror https://hf-mirror.com
```

下载内容：

- `rag_qa/models/bge-m3`（约 2.3GB）
- `rag_qa/models/bge-reranker-large`（约 2.2GB）
- `rag_qa/models/bert-base-chinese`（约 400MB）

意图分类模型不在此脚本中下载，需通过 `scripts/train_intent.py` 训练，或将已有 `model.safetensors` 放入 `rag_qa/core/bert_query_classifier/`。

### 7.5 启动依赖服务

```powershell
cd "D:\PyCharm 2026.1\KnowCourseQA\docker\milvus_redis"
docker compose up -d
docker compose ps
```

默认端口：etcd `2379`，MinIO `9002/9003`，Milvus `19530/9091`，Redis `6379`。
若宿主机的 9002/9003 也被占用，需在 compose 中调整宿主机端口；Milvus 使用容器内地址 `milvus-minio:9000`，不受宿主机端口影响。

### 7.6 初始化数据库

```powershell
cd "D:\PyCharm 2026.1\KnowCourseQA"

# 创建 Milvus 数据库（默认 course）
python scripts/init_milvus.py

# 创建 MySQL 表并导入 FAQ CSV
python scripts/init_mysql.py --csv "path\to\your_faq.csv"
```

FAQ CSV 支持中英文列名：

```text
subject_name / 学科名称
question     / 问题
answer       / 答案
```

### 7.7 灌入课程文档

```powershell
python scripts/ingest.py --dir "rag_qa\data\ai_data"
```

目录命名约定：`<source>_data`，例如 `ai_data`、`java_data`。
`source` 会写入向量元数据，并与 `config.ini` 的 `valid_sources` 对应。

### 7.8 训练意图分类模型

```powershell
python scripts/train_intent.py
```

默认配置：

- 底座：`rag_qa/models/bert-base-chinese`
- 训练：`chatgpt_generate_200.jsonl` + `training_data_1000.json`（共 1954 条）
- 验证：`chatgpt_generate_200_query.jsonl`（98 条）
- 3 epochs，batch 16，学习率 2e-5，max_length 128，seed 42
- 输出：`rag_qa/core/bert_query_classifier`

本机实测该配置在 98 条验证集上的准确率为 1.0；由于验证集规模有限，该数值不能代表泛化性能。

### 7.9 启动服务

```powershell
cd "D:\PyCharm 2026.1\KnowCourseQA"
python -m uvicorn app:app --host 0.0.0.0 --port 8003
```

访问：

- 页面：<http://localhost:8003>
- 健康检查：<http://localhost:8003/health>
- API 文档：<http://localhost:8003/docs>

### 7.10 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 健康检查 |
| GET | `/api/sources` | 可用学科列表 |
| POST | `/api/create_session` | 创建会话 |
| POST | `/api/query` | 非流式查询；仅覆盖 BM25 快路径，RAG 需求返回 WebSocket 提示 |
| WS | `/api/stream` | 完整问答与流式输出 |
| GET | `/api/history/{session_id}` | 查询会话历史 |
| DELETE | `/api/history/{session_id}` | 清除会话历史 |

### 7.11 复现注意事项

1. 仓库不包含课程 PDF、FAQ CSV 与模型权重；需按 7.4–7.7 节自行准备。
2. `rag_qa/data/`、`mysql_qa/data/`、`rag_qa/models/`、`config.ini`、`.env`、`legacy/` 均不进入版本库。
3. 灌库时目录名必须与 `valid_sources` 对应；否则前端学科过滤无法命中。
4. 意图模型缺失时系统会降级为“默认专业咨询”，但意图路由不准确；建议先训练。
5. LLM 生成具有非确定性；如需严格复现，应在实验记录中固定模型版本、温度参数与 Prompt 版本（当前代码中温度为默认值/策略选择使用 0.1，待补充完整参数记录）。
6. 训练脚本固定 `seed=42`，但不同硬件与依赖版本仍可能产生差异。

## 8. 当前局限与后续工作

### 8.1 当前局限

1. **缺少系统性评估**：当前只有小规模意图分类验证集；RAG 的召回率、MRR、Faithfulness 等指标尚未形成完整实验报告。`rag_qa/rag_assesment/` 中保留了 RAGAS 评估脚本与样例数据，但未接入统一评测流程。
2. **验证集规模小**：意图分类仅使用 98 条验证样本，准确率 1.0 不足以说明泛化能力；需要更大规模、跨学科的测试集。
3. **缺省无课程数据**：仓库不包含课程资料，Milvus 集合初始为空；RAG 效果依赖使用者自行灌入的数据质量。
4. **意图分类依赖标注数据**：训练数据为合成/半自动生成，可能存在标签噪声；领域偏移会影响“通用知识/专业咨询”的判定。
5. **策略选择增加 LLM 调用**：`StrategySelector` 每次专业咨询会额外调用一次 LLM，增加延迟与成本；策略输出不稳定时仅回退到直接检索。
6. **非流式接口能力不完整**：`/api/query` 仅覆盖 BM25 快路径；RAG 必须通过 WebSocket，接口一致性不足。
7. **缺少认证与限流**：`app.py` 的 CORS 为 `*`，REST/WebSocket 均未做身份认证、限流或租户隔离；会话历史包含用户问题，存在隐私风险。
8. **缺少自动化测试与 CI**：当前没有单元测试、集成测试或持续集成配置；重构后的回归保障主要依赖手工验证。
9. **部署与运维成本**：需要同时维护 MySQL、Redis、Milvus、etcd、MinIO；Docker 镜像拉取与端口冲突会增加部署复杂度。
10. **CPU 推理开销**：BGE-M3 与 Reranker 体积较大，CPU 环境下启动与检索延迟较高；GPU 适配与批处理优化尚未系统评估。
11. **学科与集合配置为静态**：`valid_sources`、Milvus 数据库/集合名需手工配置，缺少动态学科管理。
12. **数据合规**：课程资料、题库数据的版权与使用授权需由使用者确认；仓库未内置数据许可。

### 8.2 后续工作

1. 构建更大规模、跨学科的意图分类与检索评测集，报告 Precision/Recall/F1、MRR、nDCG、Faithfulness 等指标，并与 BM25-only、dense-only、RAG-only、LLM-only 基线对比。
2. 将 `rag_qa/rag_assesment/` 的 RAGAS 评估接入统一脚本，形成可重复的离线评测流程。
3. 优化检索策略：调整 dense/sparse 融合权重、Reranker 候选数、父子块粒度；评估不同嵌入模型与重排模型。
4. 降低 LLM 成本：对策略选择与生成结果做缓存；评估本地模型或小模型替代方案。
5. 完善接口一致性：为非流式 REST 提供 RAG 结果，或明确将 RAG 限定为流式接口。
6. 增加认证、限流、会话隔离与日志脱敏；评估多租户部署。
7. 增加单元测试、集成测试与 CI；为配置加载、BM25 阈值、文档切分、Milvus 写入等关键路径补充回归测试。
8. 支持增量灌库、文档版本管理与去重；避免重复写入与过期知识残留。
9. 增加可观测性：检索耗时、重排耗时、LLM token 用量、命中率、失败率等指标。
10. 支持动态学科管理与更细粒度的权限控制。

## 9. 待补充信息

以下内容无法从当前仓库直接确认，需项目作者补充：

1. 课程资料的来源、规模、清洗流程与授权情况；
2. FAQ 题库的规模、学科分布、标注规范与质量评估；
3. 意图分类训练数据的生成方式、人工校验比例与标签一致性；
4. 完整的 RAG 评测结果、对比基线、实验环境与硬件配置；
5. 生产/演示部署的并发量、响应时间与资源占用；
6. 论文层面的贡献边界与作者分工（尤其是第 5 节 B/C 类条目的最终归属）；
7. 项目许可证与第三方数据/模型的许可信息。

---

**文档说明**：本文档依据当前仓库代码与配置整理。若后续调整模块结构、Milvus 命名、模型版本或评测方案，应同步更新本文档，避免文档与实现不一致。
