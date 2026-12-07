# 知课问答 (KnowCourse QA)

学科课程智能问答系统：**MySQL/BM25 精确问答 + Milvus 向量检索 + BGE 重排 + LLM 生成**，提供 FastAPI REST / WebSocket 接口和单页网页前端。

> 本项目基于教学项目改造而来。上传或商用前，请先确认原项目代码、课程资料、题库数据的授权范围。课程 PDF、CSV、模型权重均未包含在仓库中。

## 功能

- FAQ 精确/相似问题匹配：MySQL + Redis + BM25
- RAG 混合检索：BGE-M3 dense + sparse，Milvus Hybrid Search
- BGE-Reranker 重排
- 意图分类（通用知识 / 专业咨询）与检索策略选择（直接 / HyDE / 子查询 / 回溯）
- 多轮会话历史（MySQL）
- FastAPI REST + WebSocket 流式输出
- 单页前端 `static/index.html`

## 架构

```text
浏览器 (static/index.html)
        │ REST / WebSocket
        ▼
FastAPI (app.py)
        │
IntegratedQASystem (new_main.py)
   ├─ BM25Search (MySQL jpkb + Redis 缓存)
   └─ RAGSystem (rag_qa/core/new_rag_system.py)
        ├─ QueryClassifier (BERT 意图分类)
        ├─ StrategySelector (检索策略)
        ├─ VectorStore (BGE-M3 + Milvus + Reranker)
        └─ LLM (OpenAI 兼容接口)
```

## 目录结构

```text
.
├─ app.py                      # FastAPI / WebSocket 入口
├─ new_main.py                 # MySQL → RAG → LLM 业务编排
├─ base/                       # 配置、日志
├─ mysql_qa/                   # MySQL / Redis / BM25
├─ rag_qa/
│  ├─ core/                    # RAG 核心：检索、生成、意图、策略、文档切块
│  ├─ edu_document_loaders/    # PDF/DOCX/PPTX/图片 OCR 加载器
│  ├─ edu_text_spliter/        # 中文切分
│  ├─ classify_data/           # 意图分类训练数据
│  ├─ models/                  # 模型目录（不提交，脚本下载）
│  └─ data/                    # 课程资料（不提交，自行放置）
├─ static/index.html           # 前端页面
├─ docker/milvus_redis/        # Milvus / etcd / MinIO / Redis 编排
├─ scripts/                    # 下载模型、初始化库、灌库、训练脚本
├─ config.example.ini          # 配置模板
├─ requirements.txt
└─ legacy/                     # 旧教学代码（本地保留，不提交）
```

## 环境要求

- Python 3.11
- MySQL 8（默认 `localhost:3307`）
- Docker + Docker Compose（Milvus、etcd、MinIO、Redis）
- 内存建议 8GB+，磁盘预留 10GB+（模型约 4.9GB）

## 快速开始

### 1. 安装依赖

```powershell
cd "D:\PyCharm 2026.1\KnowCourseQA"
python -m venv .venv
.venv\Scripts\Activate.ps1

# pymilvus 2.5.x 仍依赖 pkg_resources，setuptools 81+ 已移除
pip install "setuptools<81"
pip install -r requirements.txt
```

如果 `import torch` 失败，按 CPU/GPU 版本单独安装，例如 CPU：

```powershell
pip install torch --index-url https://download.pytorch.org/whl/cpu
```

### 2. 下载模型

```powershell
# 国内网络建议使用镜像
python scripts/download_models.py --mirror https://hf-mirror.com
```

下载到：

- `rag_qa/models/bge-m3`（约 2.3GB）
- `rag_qa/models/bge-reranker-large`（约 2.2GB）
- `rag_qa/models/bert-base-chinese`（约 400MB）

### 3. 配置

```powershell
copy config.example.ini config.ini
copy .env.example .env
```

编辑 `.env`，至少填写：

- `DASHSCOPE_API_KEY`
- `MYSQL_PASSWORD`

配置优先级：**`.env` > 系统环境变量 > `config.ini`**。
`config.ini` 和 `.env` 都已被 `.gitignore` 忽略，**不要提交**。

### 4. 启动 Milvus / Redis

```powershell
cd "D:\PyCharm 2026.1\KnowCourseQA\docker\milvus_redis"
docker compose up -d
docker compose ps
```

默认端口：etcd 2379、MinIO 9002/9003、Milvus 19530/9091、Redis 6379。
如果本机 9000/9001 已被其他 MinIO 占用，本项目已改用 9002/9003，可在 compose 中调整。

### 5. 初始化 MySQL 和 Milvus

```powershell
cd "D:\PyCharm 2026.1\KnowCourseQA"

# 创建 course 数据库（全新 Milvus 只有 default）
python scripts/init_milvus.py

# 建表并导入 FAQ CSV（列名支持 subject_name/question/answer 或 学科名称/问题/答案）
python scripts/init_mysql.py --csv "path\to\your_faq.csv"
```

如果没有 CSV，可先跳过，只使用 RAG；但 BM25 精确问答需要先导入数据。

### 6. 灌课程文档到 Milvus

```powershell
python scripts/ingest.py --dir "rag_qa\data\ai_data"
```

目录命名建议为 `<source>_data`（如 `ai_data`、`java_data`），`source` 会写入向量元数据，用于前端学科过滤。
支持 `.txt / .md / .pdf / .docx / .ppt / .pptx / .jpg / .png`。PDF/图片会走 OCR，首次运行较慢。

### 7. 训练意图分类模型（首次必须）

```powershell
python scripts/train_intent.py
```

默认输出到 `rag_qa/core/bert_query_classifier`。
App 启动时会加载该模型；如果缺少权重，会自动降级为“默认按专业咨询处理”（仍可启动，但意图路由不准确）。你也可以把已有的 `model.safetensors` 放到该目录。

### 8. 启动服务

```powershell
python -m uvicorn app:app --host 0.0.0.0 --port 8003
```

打开：

- 页面：<http://localhost:8003>
- 健康检查：<http://localhost:8003/health>
- API 文档：<http://localhost:8003/docs>

> 也可以运行 `python app.py`，但推荐上面的 uvicorn 命令，避免模块被重复导入、模型重复加载。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 健康检查 |
| GET | `/api/sources` | 可用学科列表 |
| POST | `/api/create_session` | 创建会话 |
| POST | `/api/query` | 非流式查询（需要 RAG 时返回提示） |
| WS | `/api/stream` | 流式查询 |
| GET | `/api/history/{session_id}` | 查询历史 |
| DELETE | `/api/history/{session_id}` | 清除历史 |

## 数据布局

```text
mysql_qa/data/your_faq.csv        # FAQ：subject_name, question, answer
rag_qa/data/ai_data/*             # 课程资料，source=ai
rag_qa/data/java_data/*           # 课程资料，source=java
```

`rag_qa/data/` 和 `mysql_qa/data/` 均已被 `.gitignore` 忽略，请自带数据。

## 常见问题

- **`ModuleNotFoundError: No module named 'pkg_resources'`**
  执行 `pip install "setuptools<81"`。

- **Hugging Face 下载超时 / Xet 报错**
  使用 `python scripts/download_models.py --mirror https://hf-mirror.com`。脚本已设置 `HF_HUB_DISABLE_XET=1`。

- **`database not found: course`**
  执行 `python scripts/init_milvus.py`。

- **MinIO 端口被占用**
  修改 `docker/milvus_redis/docker-compose.yml` 中 MinIO 的宿主机端口；Milvus 使用容器内地址，不受影响。

- **`python app.py` 端口被占用 / 初始化两次**
  使用 `python -m uvicorn app:app --host 0.0.0.0 --port 8003`。

- **RAG 回答“信息不足”**
  Milvus 集合为空，先执行 `python scripts/ingest.py`。

## 安全

- 不要提交 `config.ini`、`.env`、日志、数据库文件。
- 如果 API Key 曾经出现在聊天、日志或公开仓库中，请立即在服务商后台轮换。
- 课程 PDF、题库 CSV、模型权重请确认版权/授权后再分发。

## License

未指定。基于教学项目改造，发布前请确认原项目授权并补充 LICENSE。
