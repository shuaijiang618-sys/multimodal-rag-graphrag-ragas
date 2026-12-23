# Multimodal RAG + GraphRAG + Ragas

面向技术 PDF 的多模态检索增强问答系统。样例域为 Apache Flink 教材：支持文本与图片入库、混合检索问答、Ragas 自动评估和人工审批，并预留 GraphRAG 扩展。

## 功能

- **建库**：PDF → Dots.OCR 分页解析 → Markdown 预览 → 标题/语义切分 → 图片落盘 → 写入 Milvus
- **问答**：纯文本、纯图片、图文混合提问；答案带引用来源和相关图片
- **检索**：Milvus 稠密向量 + BM25 稀疏混合检索；知识库路径支持查询改写与重排
- **质量闭环**：Ragas 评估答案相关性；分数低于 0.7 进入人审；驳回后可联网搜索补全
- **GraphRAG**：`multi_hop` 意图可接入图问答；默认关闭，图端口未就绪时回退向量检索

## 技术栈

| 层级 | 选型 |
|------|------|
| 语言 | Python 3.11+ |
| 编排 | LangGraph + LangChain |
| 向量库 | Milvus（`pymilvus`） |
| 文档解析 | Dots.OCR（本地 vLLM）+ PyMuPDF |
| 模型 | OpenAI 兼容 LLM；阿里云 DashScope 多模态与嵌入 |
| 评估 | Ragas |
| 界面 | Gradio + CLI |
| 观测 | Langfuse（默认关闭） |
| 会话 | LangGraph Checkpointer（默认内存，生产可切 PostgreSQL） |

## 仓库结构

```
.
├── 代码/
│   ├── Multimodal_RAG/     # 主工程
│   │   ├── main.py         # 建库 Gradio
│   │   ├── graph/          # LangGraph 问答编排
│   │   ├── milvus_db/      # Milvus 集合与检索
│   │   ├── dots_ocr/       # PDF / 版面解析
│   │   ├── splitters/      # Markdown 切分
│   │   ├── evaluate/       # Ragas 评估封装
│   │   ├── utils/          # 配置、中间件、观测、安全
│   │   └── tests/          # 单元测试与门禁
│   ├── requirements.txt
│   └── graphrag-main/      # Microsoft GraphRAG 参考源码
├── docs/                   # PRD、宪法、规格与验证报告
└── 课件/                   # 开发约定
```

问答图的唯一真相源是 `代码/Multimodal_RAG/graph/qa_graph.py`。CLI 与 Gradio 只做入口适配。

## 环境准备

1. 安装 Python 3.11+，并准备可访问的 Milvus。
2. 建库需要本地 Dots.OCR / vLLM 服务（默认 `127.0.0.1:6006`）。
3. 安装依赖：

```bash
cd 代码
pip install -r requirements.txt
```

4. 复制配置模板并填写真实值。不要把 `.env` 提交到仓库。

```bash
cd Multimodal_RAG
cp .env.example .env
```

常用必填项：

| 能力 | 配置 |
|------|------|
| 文本 LLM | `OPENAI_API_KEY`、`OPENAI_BASE_URL` |
| 多模态 / 嵌入 | `ALIBABA_API_KEY`、`ALIBABA_BASE_URL` |
| 知识库 | `MILVUS_URI`、`MILVUS_USER`、`MILVUS_PASSWORD` |
| 建库路径 | `RAG_OUTPUT_DIR`、`RAG_IMAGES_DIR` |

完整配置见 [`docs/CONFIG.md`](docs/CONFIG.md)。修改配置后需要重启进程。

## 启动

在 `代码/Multimodal_RAG` 目录下执行：

```bash
# 建库界面
python main.py

# 对话界面
python -m graph.workflow_gradio

# 命令行问答
python -m graph.workflow
```

CLI 输入约定：纯文本直接提问；纯图片输入文件路径；图文混合用 `文本&图片路径`。低分人审时输入 `approve` 或 `rejected`。

## 测试

```bash
cd 代码/Multimodal_RAG
python -m pytest -q
```

黄金集离线回归使用 FakeRetriever 和 `eval/golden_set.json`，不依赖真实 Milvus 或 LLM。

## 文档

- 产品需求：[`docs/PRD-多模态RAG-GraphRAG-Ragas.md`](docs/PRD-多模态RAG-GraphRAG-Ragas.md)
- 工程约束：[`docs/constitution.md`](docs/constitution.md)
- 配置说明：[`docs/CONFIG.md`](docs/CONFIG.md)
- 改进项与验证：[`docs/改进差距分析-并发意图上下文中间件沙箱观测.md`](docs/改进差距分析-并发意图上下文中间件沙箱观测.md)

## 说明

- GraphRAG 主路径默认关闭（`GRAPHRAG_ENABLED=false`）。当前仓库提供接入端口，尚未把 Neo4j 图库作为默认运行时。
- 联网搜索默认关闭。开启后需配置 `ZHIPU_API_KEY`，并把出站主机加入 `EGRESS_ALLOWLIST`。
- 生产环境建议开启 Langfuse，并将 Checkpointer 切换为 PostgreSQL。
