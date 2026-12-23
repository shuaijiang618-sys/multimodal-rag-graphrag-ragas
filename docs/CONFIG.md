# 配置说明（密钥 / Milvus / 路径外置）

对应 Spec：`docs/spec.md` v1.1.0 · Plan：`docs/plan.md` v1.1.0  

**重要：** 修改配置后必须**重启**相关进程后才会生效（不支持热更新）。

模板文件：`代码/Multimodal_RAG/.env.example` → 复制为同目录 `.env`（勿提交仓库）。

---

## 1. 环境变量一览

| 变量 | 类别 | 何时必填 |
|------|------|----------|
| `LLM_PROVIDER` | 开关 | 可选，默认 `openai` |
| `OPENAI_API_KEY` | 密钥 | `LLM_PROVIDER=openai` |
| `OPENAI_BASE_URL` | 入口 | `LLM_PROVIDER=openai` |
| `ENABLE_MULTIMODAL` | 开关 | 可选，默认 `true` |
| `ALIBABA_API_KEY` | 密钥 | `ENABLE_MULTIMODAL=true` |
| `ALIBABA_BASE_URL` | 入口 | `ENABLE_MULTIMODAL=true` |
| `ENABLE_WEB_SEARCH` | 开关 | 可选，默认 `false` |
| `ZHIPU_API_KEY` | 密钥 | 仅 `ENABLE_WEB_SEARCH=true` |
| `MILVUS_URI` | 向量库 | 知识库读写/检索 |
| `MILVUS_USER` | 向量库 | 同上 |
| `MILVUS_PASSWORD` | 向量库 | 同上 |
| `MILVUS_DB_NAME` | 向量库 | **当前不使用，可留空** |
| `RAG_OUTPUT_DIR` | 路径 | 解析建库；同时作为默认**允许读根**之一 |
| `RAG_IMAGES_DIR` | 路径 | 含图入库；同时作为默认**允许读根**之一 |
| `RAG_ALLOWED_READ_ROOTS` | 路径 | **可选**；附加只读根，用 **`os.pathsep`** 分隔（POSIX `:` / Windows `;`） |
| `RAG_UPLOAD_DIR` | 路径 | **可选**；Gradio 上传落盘目录；空则回退 `RAG_IMAGES_DIR` |
| `ENABLE_LANGFUSE` | 观测 | 可选，默认 `false`；**生产建议 `true`** |
| `LANGFUSE_PUBLIC_KEY` | 观测 | 启用观测时建议配置；缺则降级 |
| `LANGFUSE_SECRET_KEY` | 观测 | 同上 |
| `LANGFUSE_HOST` | 观测 | 可选，默认 `https://cloud.langfuse.com` |
| `LANGFUSE_TIMEOUT_MS` | 观测 | 可选，默认 `2000`；非法回退 2000 |
| `CHECKPOINT_BACKEND` | 会话 | 可选，默认 `memory`；仅 `memory`\|`postgres`；**生产必须 `postgres`** |
| `CHECKPOINT_POSTGRES_URI` | 会话 | `CHECKPOINT_BACKEND=postgres` 时必填 |
| `CHECKPOINT_TTL_SECONDS` | 会话 | 可选，默认 `604800`（7 天）；≤0 回退默认 |
| `CHECKPOINT_CONNECT_TIMEOUT_MS` | 会话 | 可选，默认 `3000` |
| `INTENT_CONFIDENCE_THRESHOLD` | 意图 | 可选，默认 `0.65`；非法/越界回退 `0.65`（日志 `[intent-config]`） |
| `INTENT_TIMEOUT_MS` | 意图 | 可选，默认 `5000`；非法/非正回退 `5000` |
| `CTX_WINDOW_TURNS` | 上下文 | 可选，默认 `10`；非法/非正回退 `10`（`[ctx-config]`） |
| `CTX_SUMMARY_MAX_CHARS` | 上下文 | 可选，默认 `2000`；摘要最大字符 |
| `CTX_SUMMARY_TIMEOUT_MS` | 上下文 | 可选，默认 `8000` |
| `CTX_MEMORY_TTL_SECONDS` | 长期记忆 | 可选，默认 `2592000`（30 天） |
| `CTX_MEMORY_MIN_SCORE` | 长期记忆 | 可选，默认 `0.7`；**仅写入门**，不改评估路由阈值 |
| `CTX_MEMORY_WRITE_WITHOUT_SCORE` | 长期记忆 | 可选，默认 `false`；无评估分时默认不写 |
| `RATE_LIMIT_GLOBAL_CONCURRENCY` | 限流 | 可选，默认 `8`；非法/非正回退 `8`（`[rate-config]`） |
| `RATE_LIMIT_USER_MAX` | 限流 | 可选，默认 `10`；每用户窗口内最大启动次数 |
| `RATE_LIMIT_USER_WINDOW_SECONDS` | 限流 | 可选，默认 `60` |
| `DEP_TIMEOUT_LLM_MS` | 依赖 | 可选，默认 `60000` |
| `DEP_TIMEOUT_EMBED_MS` | 依赖 | 可选，默认 `30000` |
| `DEP_TIMEOUT_MILVUS_MS` | 依赖 | 可选，默认 `10000` |
| `DEP_TIMEOUT_WEB_MS` | 依赖 | 可选，默认 `15000` |
| `DEP_MAX_RETRIES` | 依赖 | 可选，默认 `2`（额外重试次数；`0` 合法表示不重试） |
| `DEP_RETRY_BACKOFF_MS` | 依赖 | 可选，默认 `200`；重试间隔 |
| `EGRESS_ALLOWLIST` | 出站 | 可选，默认空=**拒绝一切工具出站**；逗号分隔精确主机或 `*.domain` |
| `EGRESS_WEB_SEARCH_HOST` | 出站 | 可选，默认 `open.bigmodel.cn`；须被 allowlist 匹配才得出站成功 |
| `TOOL_TIMEOUT_MS` | 工具沙箱 | 可选，默认 `15000` |
| `TOOL_QUOTA_USER_MAX` | 工具沙箱 | 可选，默认 `20`；每用户窗口内次数 |
| `TOOL_QUOTA_WINDOW_SECONDS` | 工具沙箱 | 可选，默认 `60` |
| `TOOL_OUTPUT_MAX_BYTES` | 工具沙箱 | 可选，默认 `65536`（UTF-8）；超限截断 |
| `TOOL_GLOBAL_CONCURRENCY` | 工具沙箱 | 可选，默认 `4` |
| `INGEST_MAX_RUNNING` | 建库作业 | 可选，默认 `2`；最大同时 running 数 W；非法/非正回退 `2`（`[ingest-config]`） |
| `INGEST_QUEUE_MAX` | 建库作业 | 可选，默认 `8`；最大 queued 深度 Q；**`0` 合法**（不允许排队）；非法/负回退 `8` |
| `INGEST_JOB_TIMEOUT_MS` | 建库作业 | 可选，默认 `600000`（10 分钟）；单作业超时；非法/非正回退 `600000` |
| `MW_TENANT_REQUIRED` | 中间件 | 可选，默认 `true`；强制请求携带 `tenant_id`；非法回退 `true`（`[mw-config]`）；设为 `false` 则失去强制租户验收语义 |
| `MW_CACHE_ENABLED` | 中间件 | 可选，默认 `true`；成功最终答案短 TTL 缓存 |
| `MW_CACHE_TTL_SECONDS` | 中间件 | 可选，默认 `60`；非法/非正回退 `60` |
| `MW_AUDIT_ENABLED` | 中间件 | 可选，默认 `true`；进程内可查询审计缓冲 |
| `RETR_REWRITE_ENABLED` | 检索改写/重排 | 可选，默认 `true`；是否在 `retriever_node` 管线中启用查询改写；非法布尔回退 `true`（`[retr-config]`） |
| `RETR_RERANK_ENABLED` | 检索改写/重排 | 可选，默认 `true`；是否启用结果重排；非法布尔回退 `true`（`[retr-config]`） |
| `RETR_TOP_K` | 检索改写/重排 | 可选，默认 `5`；检索与截断 Top-K；非法/非正回退 `5`（`[retr-config]`） |
| `GOLDEN_SET_PATH` | 黄金集回归 | 可选，默认 `eval/golden_set.json`；相对包根；空串回退默认并打 `[retr-config]` |
| `GRAPHRAG_ENABLED` | GraphRAG 主路径 | 可选，默认 `false`；为 true 且图端口就绪时 `multi_hop`→`graph_qa_node`；非法布尔回退 `false`（`[graph-config]`） |

相对路径相对于 `代码/Multimodal_RAG` 包根解析。

**检索改写/重排与黄金集（SPEC-GOLDEN-EVAL-RERANK-REWRITE）：** 管线顺序为 rewrite → search → rerank → `[:K]`，挂载点为 `retriever_node`（`search_context` 工具路径本迭代不强制改造）。改写/重排故障 fail-open（日志 `[retr-rewrite]` / `[retr-rerank]`）。CI **硬门禁**为离线 FakeRetriever + `eval/golden_set.json`（≥5 条），**不**要求实网 Milvus/LLM。

**GraphRAG 主路径融合（SPEC-GRAPHRAG-MAINPATH-FUSION）：** 默认关闭。开启且就绪时意图分流 `multi_hop`→图问答；未就绪或 `ask` 失败降级向量路径并打 `[graph-degraded]`。统一引用字段 `{source_type, id_or_key, snippet}`。本迭代**不含** Neo4j 抽取入库；CI **硬门禁**为 Fake GraphQA 端口，**不**要求实网 Neo4j。

**建库作业范围：** `INGEST_*` 约束的是 PDF→知识库路径（`main.save_to_knowledge` 提交的作业）。`save_context` 长期记忆写路径的无界线程池**不在本迭代强制改造**，二者隔离。

**多租户作用域：** 检索/长期记忆写入使用 `scoped_user={tenant_id}__{user_id}`（总长≤64），与启用强制租户前的纯 `user` 键**不自动迁移**。

### 1.2 Langfuse 观测（SPEC-OBS-LANGFUSE-001）

- 默认关闭；开启且密钥有效时，问答主路径产生 `qa_request` root trace 与节点 span。  
- 开启但缺密钥 / 后端失败 / 超时：日志前缀 `[langfuse-degraded]`，**不阻断问答**。  
- 检索预览写入观测时每条最多 200 字；不写密钥明文。

**成本/质量看板与反馈（SPEC-OBS-LANGFUSE-COST-QUALITY-FEEDBACK）：**

| 逻辑指标 | 信号 |
|----------|------|
| 延迟 | 既有节点 span 时长（本迭代不强制另写 `duration_ms`） |
| 错误/降级 | `[langfuse-degraded]` |
| 低分率相关 | span 属性 `evaluation_score`；`quality_below_threshold`（`score < 0.7`，与人审阈值一致） |
| 人审通过率相关 | `human_review` 反馈（`recorder.feedbacks`：decision=`approve`/`rejected`） |
| 用量相关 | 生成 span 属性 `tokens_in` / `tokens_out`（有则写，无则跳过） |

- **不做** `cost_usd` 单价估算；合入硬门禁为 Fake/`MemoryRecorder`，**不**要求实网 Langfuse。

### 1.3 Checkpointer 会话持久化（SPEC-CHK-PERSIST-001）

- **进程默认** `CHECKPOINT_BACKEND=memory`（本地友好）。  
- **生产 / 多实例必须** `CHECKPOINT_BACKEND=postgres`，并配置 `CHECKPOINT_POSTGRES_URI`。  
- **警告（memory）：** 内存模式**不可跨重启、不可跨实例**恢复人审与会话短期状态。  
- `postgres` 模式下后端不可用 / 缺 URI / 认证失败：**硬失败**（日志前缀 `[checkpointer-fatal]`），**禁止**静默降级为 memory。  
- 会话 TTL 默认 7 天；过期恢复提示「会话已失效」。  
- **不**自动在 Redis 与 Postgres 之间迁移旧会话；切换后端后旧会话不可恢复。  
- 人工冒烟（非合入硬门禁）：配置真实 Postgres → 进入人审 → 重启进程 → 同 `thread_id` 恢复。

### 1.4 Intent 意图路由（SPEC-INTENT-ROUTE-001）

- 主路径：`process_input` → `intent_node` → `route_by_intent`（显式 `INTENT_ROUTE_TABLE`）。  
- **置信阈值**默认 `0.65`：规范化后 `confidence < 阈值` → 强制澄清（`clarify_node`）；不改写原始 `intent` 字段。  
- **仅图像**（`input_type=only_image`）短接 `image_search` → `retriever_node`，不调用分类 LLM。  
- **联网关**（`ENABLE_WEB_SEARCH=false`）且意图为 `web_fallback` → `web_disabled_node`，用户文案含 **「联网未启用」**。  
- In-Scope 意图与下游摘要：

| 意图 | 下游节点 |
|------|----------|
| `chitchat` | `chitchat_node` → END |
| `kb_qa` | `first_chatbot`（可检索） |
| `image_search` | `retriever_node` |
| `clarify` | `clarify_node` → END |
| `refuse` | `refuse_node` → END |
| `web_fallback` | `fourth_chatbot` 或 `web_disabled_node`（按开关） |
| `multi_hop`（规范） | → `kb_qa` |
| `ops_ingest`（规范） | → `refuse` |

### 1.5 上下文滑动窗口与长期记忆（SPEC-CTX-MEMORY-001）

- **短记忆**：`process_input` → `prepare_context` → …；超出 `CTX_WINDOW_TURNS`（默认 10）则摘要更早轮次，状态为「摘要 + 最近 N 轮」；失败有界并记 `[ctx-summary-degraded]`。  
- **长记忆**：写入经 `write_long_term` 门禁——短路径（闲聊/澄清/拒答/联网未启用）默认不写；无评估分默认不写；`evaluate_score < CTX_MEMORY_MIN_SCORE` 不写；规范化全文相等则去重（不增条、刷新时间戳）。  
- **TTL**：`search_context` 在用户过滤上叠加 `timestamp >= now - TTL`；过期不命中。  
- 日志前缀：`[ctx-config]` / `[ctx-summary]` / `[ctx-summary-degraded]` / `[ctx-memory-skip]` / `[ctx-memory-degraded]`。

### 1.7 Egress 与工具沙箱（SPEC-EGRESS-TOOL-SANDBOX-001）

- **出站**：应用层 allowlist（非企业透明代理产品）；空名单 deny-all；`EGRESS_WEB_SEARCH_HOST` 必须被名单匹配，`my_search` 才可能出站成功。  
- **工具**：超时（与 `DEP_TIMEOUT_WEB_MS` 取更严）、每用户配额、全局工具并发、输出 UTF-8 截断标记 `…[tool-output-truncated]`。  
- 日志前缀：`[egress-config]` / `[egress-deny]` / `[tool-quota]` / `[tool-concurrency]` / `[tool-timeout]` / `[tool-output-limit]`。

### 1.6 API 限流与依赖超时/重试（SPEC-RATE-RESILIENCE-001）

- **入口**：CLI `execute_graph` / Gradio `submit_llm` 共用准入；默认全局并发 `8`，每用户 `10` 次 / `60` 秒；**背压为立即拒绝**（本迭代无排队）。  
- **依赖**：LLM / 嵌入 / Milvus / 联网均有单次超时；可重试失败（429/5xx/超时）额外最多 `DEP_MAX_RETRIES`（默认 2）次，间隔 `DEP_RETRY_BACKOFF_MS`。  
- 非法配置：**回退默认** + `[rate-config]` 告警；禁止半开成无超时/无限重试/无并发上限。  
- 用户文案：过载「系统繁忙，请稍后再试。」；依赖失败「依赖服务暂时不可用，请稍后再试。」  
- 日志前缀：`[rate-config]` / `[rate-limit]` / `[dep-timeout]` / `[dep-retry]` / `[dep-exhausted]`。

### 1.1 路径 Jail 与用户过滤（SPEC-SEC-JAIL-FILTER-001）

- **允许读根** = 已配置的 `RAG_OUTPUT_DIR` ∪ `RAG_IMAGES_DIR` ∪ `RAG_ALLOWED_READ_ROOTS`；全部为空时禁止按路径读本地文件。  
- Gradio 上传须先落入 `RAG_UPLOAD_DIR`（或 images），禁止直接信任系统全局 temp。  
- **用户标识**：strip 后长度 1..64，仅 `[A-Za-z0-9_.-]`；非法/空则硬失败（「过滤条件非法或用户标识无效」），禁止无过滤全库检索。  
- 路径越界对外：「路径不允许或无法读取」或「允许读路径根未配置」；不回显文件正文。  
- **本迭代不改**知识库主检索的 filename 过滤（若日后用户可控输入参与过滤，须走同一安全构造）。

---

## 1.1 Capability Registry 默认逻辑 ID

对应 Spec：`docs/spec-registry-workflow-unify.md` · Plan：`docs/plan-registry-workflow-unify.md`  

本迭代按**固定逻辑 ID**解析 LLM / Tool / Retriever（**无** `REGISTRY_*` 实现档案切换环境变量；切换厂商/档案留后续迭代）。

| 逻辑 ID | 含义 |
|---------|------|
| `llm.text` | 文本对话 LLM（闲聊/意图/摘要/评估等文本路径） |
| `llm.multimodal` | 多模态对话 LLM（主问答/绑工具路径） |
| `tool.search_context` | 上下文检索工具（知识库上下文） |
| `tool.web_search` | 联网搜索工具（仍受 `ENABLE_WEB_SEARCH` 与 Egress/工具沙箱约束） |
| `retriever.kb_default` | 默认知识库检索器 |

解析失败（未知 ID / 缺配置）显式失败，且错误与日志不回显密钥。

---

## 2. 能力 → 必填对照

| 能力 | 开关/入口 | 必填项 |
|------|-----------|--------|
| 文本 LLM | `LLM_PROVIDER=openai`（默认） | `OPENAI_API_KEY` + `OPENAI_BASE_URL` |
| 多模态 / 嵌入 | `ENABLE_MULTIMODAL=true`（默认） | `ALIBABA_API_KEY` + `ALIBABA_BASE_URL` |
| 联网搜索 | `ENABLE_WEB_SEARCH=true` | `ZHIPU_API_KEY` |
| 知识库 | 建库入库 / 问答检索 | `MILVUS_URI` + `MILVUS_USER` + `MILVUS_PASSWORD` |
| 建库写盘 | `main.py` 解析入库 | `RAG_OUTPUT_DIR` + `RAG_IMAGES_DIR`（且需多模态开） |

未启用联网搜索时，**可不配置** `ZHIPU_API_KEY`。

---

## 3. 迁移说明

相对旧课程代码，请新增：

- `MILVUS_URI` / `MILVUS_USER` / `MILVUS_PASSWORD`（取代源码内写死连接）
- `RAG_OUTPUT_DIR` / `RAG_IMAGES_DIR`（取代本机绝对路径）
- `ENABLE_WEB_SEARCH` / `ENABLE_MULTIMODAL` / `LLM_PROVIDER`

原有 `OPENAI_*` / `ALIBABA_*` / `ZHIPU_*` 名称保持兼容。

---

## 4. 附录：人工冒烟确认清单（AC-C1）

- [ ] 已按 `.env.example` 填好本机 `.env` 并重启进程  
- [ ] 一次依赖密钥的调用成功（或 `SMOKE_MOCK=1 python scripts/smoke_config.py` 通过）  
- [ ] 一次向量库访问成功（或冒烟 mock 断言构造参数）  
- [ ] 一次按配置路径写盘成功（产物落在 `RAG_*`）  
- [ ] 合并前执行：`python scripts/check_config_hygiene.py`  
