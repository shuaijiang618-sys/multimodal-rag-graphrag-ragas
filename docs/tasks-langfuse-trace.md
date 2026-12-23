# Tasks：Langfuse 基础 Trace（问答主路径节点 Span）

| 项 | 内容 |
|----|------|
| 任务清单 ID | TASKS-OBS-LANGFUSE-001 |
| 版本 | 1.0.0 |
| 对应 Plan | `docs/plan-langfuse-trace.md` **v1.1.0（Locked）** |
| 对应 Spec | `docs/spec-langfuse-trace.md` **v1.1.0（Clarified）** |
| 约定 | 每任务 ≤3 个文件；仅实现 Plan 已写方案；禁止改业务路由/评估阈值/检索 top_k；不覆盖其它 `docs/tasks*.md` |
| 路径前缀 | 代码相对 `代码/Multimodal_RAG/`；文档相对仓库 `docs/` |

**执行顺序：** 按 Task ID 数字序；有依赖须先完成依赖。

**阶段对照：** T01–T03 → Plan P1；T04–T05 → P2；T06–T08 → P3；T09–T11 → P4。

---

## Task T01 — 锁定 langfuse 依赖

**任务名称：** 将 `langfuse` 写入依赖清单  

**计划依据：** Plan D6、§2、§5 `requirements.txt`  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/requirements.txt`

**实施内容：**
- 若尚未包含，则增加 `langfuse`（与当前 Python/langchain 生态兼容的合理版本下限即可）。
- 不删除、不升级无关大型依赖。

**完成标准：**
- `requirements.txt` 可检索到 `langfuse`。

**验证命令：**
```bash
grep -n "langfuse" "代码/requirements.txt"
```

**禁止扩展范围：**
- 禁止借机大范围整理依赖树。
- 禁止引入 OTEL Collector、Jaeger 等本 Plan 未列依赖。

---

## Task T02 — Settings 观测字段

**任务名称：** 扩展 Settings 以支持 Langfuse 开关与凭证  

**计划依据：** Plan D1、D8、D9、D10、§4；Spec AC-S1、AC-S2  

**依赖任务：** 无（依赖已落地 cfg-ext Settings）  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/settings.py`
2. `代码/Multimodal_RAG/tests/test_settings_langfuse.py`（新建）

**实施内容：**
- 新增字段：`enable_langfuse`（`ENABLE_LANGFUSE`，默认 false）、`langfuse_public_key`、`langfuse_secret_key`、`langfuse_host`（默认 `https://cloud.langfuse.com`）、`langfuse_timeout_ms`（默认 2000）。
- 布尔非法 → false；`langfuse_timeout_ms` 非法或非正 → 回退 2000；字符串 `strip`，空串=未配置。
- 单测：默认关；`true`/`yes` 解析；非法布尔为 false；timeout 非法回退；空 key 保持 None。

**完成标准：**
- 字段可经 `get_settings()` 读取；单测全部通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_langfuse.py -q
```

**禁止扩展范围：**
- 禁止实现 tracing 模块或改 workflow。
- 禁止改其它无关密钥字段语义。

---

## Task T03 — langfuse_tracing 核心与基础单测

**任务名称：** 新建统一 tracing 封装（NoOp / wrap_node / 脱敏）  

**计划依据：** Plan D2、D3、D3a、D5、D6a、D7、D9、D11、D13、D15、D16、D19、D21、D23、§3；Spec AC-S1、AC-S2、AC-P1、AC-P3  

**依赖任务：** T01、T02  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/langfuse_tracing.py`（新建）
2. `代码/Multimodal_RAG/tests/test_langfuse_tracing.py`（新建）

**实施内容：**
- 实现 `NoOpTracer` 与可注入的 `MemoryRecorder`（或等价）供单测；`get_tracer()`：关闭/缺密钥/init 失败 → NoOp + `[langfuse-degraded]` warning；有效则 LangfuseTracer（可用 mock 客户端注入，避免单测打实网）。
- 实现 `start_qa_trace` / `end_qa_trace`：仅非 NoOp 时对外追加 `recorder.traces`（D13/D23）；写入 `user_id`（D3a）、`session_id`、`tags`。
- 实现 `wrap_node(span_name, fn)`：进入/退出 span；异常时 `status=error` + `error_summary`（D16）后重新抛出。
- 实现 `safe_span_attributes` / 截断辅助：`hit_preview` 每条 ≤200；密钥模式脱敏（D15）。
- **不**实现 CallbackHandler 主打点；**不**为 human_approval 预留必打逻辑（D21）。
- 单测至少覆盖：S1 关闭无对外 trace；S2 缺密钥 NoOp；P1 假 key 不入库；P3 user_id 优先级；截断 200；wrap 异常标记；D23 只断言 `traces` 长度。

**完成标准：**
- `tests/test_langfuse_tracing.py` 全部通过。
- 模块可 import，无业务图硬依赖。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_langfuse_tracing.py -q
```

**禁止扩展范围：**
- 禁止修改 `workflow.py` / `tools.py`（留给后续 Task）。
- 禁止接入实网作为本任务通过条件。

---

## Task T04 — CLI workflow 挂载 trace 与节点 wrap

**任务名称：** 在 `workflow.py` 入口与主路径节点接入 wrap_node  

**计划依据：** Plan D12、D13、D14、D24、§5、§7；Spec AC-T1、AC-T2、B-6  

**依赖任务：** T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow.py`

**实施内容：**
- 在 `execute_graph`（或等价主入口）于图执行前 `start_qa_trace`，结束后 `end_qa_trace`（失败降级不阻断返回）。
- 用 `wrap_node` 包装并注册：`process_input`、`first_chatbot`、`second_chatbot`、`third_chatbot`、`fourth_chatbot`、`search_context` 节点、`retriever_node`、`evaluate_node`、`web_search_node`（名称与 Plan §3.2 一致）。
- **不** wrap `human_approval`（D21）。
- 传入 `user_id`/`session_id` 来自 configurable（D3a）。

**完成标准：**
- 源码可见 `start_qa_trace`/`end_qa_trace`/`wrap_node` 与上述节点名。
- 无 CallbackHandler 作为主打点。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && rg -n "start_qa_trace|wrap_node|langfuse_tracing" graph/workflow.py && rg -n "human_approval" graph/workflow.py | head -20
```

**禁止扩展范围：**
- 禁止改路由条件与 top_k。
- 禁止本任务修改 `workflow_gradio.py`。

---

## Task T05 — Gradio workflow 对齐挂载

**任务名称：** 在 `workflow_gradio.py` 接入同一 tracing API  

**计划依据：** Plan D14、B-6；Spec AC-T1  

**依赖任务：** T03、T04（节点包装模式与 CLI 对齐）  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow_gradio.py`

**实施内容：**
- `submit_llm`（或等价）start/end trace；节点注册与 CLI 相同的 `wrap_node` 集合；不 wrap `human_approval`。
- 共用 `utils/langfuse_tracing`，禁止复制第二套上报逻辑。

**完成标准：**
- 源码含 `start_qa_trace`/`wrap_node`；与 CLI 节点集合一致（可用 rg 对比关键列表）。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && rg -n "start_qa_trace|wrap_node|langfuse_tracing" graph/workflow_gradio.py
```

**禁止扩展范围：**
- 禁止大改 Gradio UI。
- 禁止改评估阈值。

---

## Task T06 — search_context 写入检索观测属性

**任务名称：** 上下文检索 span 写入 hit_count / hit_preview  

**计划依据：** Plan D5、D22；Spec AC-T4  

**依赖任务：** T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/tools.py`
2. `代码/Multimodal_RAG/tests/test_langfuse_search_context_attrs.py`（新建）

**实施内容：**
- 在 `search_context` 成功得到命中后，调用 tracing 辅助写入当前 span：`hit_count`、`hit_preview`（每条 ≤200）。
- 失败路径走既有业务错误；若有当前 span 则按 D16 可标记 error（不改变 FilterValidationError 硬失败语义）。
- 单测：mock 命中列表，断言 recorder 属性截断与条数（不打实网）。

**完成标准：**
- 单测通过；`tools.py` 无手写 Langfuse 密钥。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_langfuse_search_context_attrs.py -q
```

**禁止扩展范围：**
- 禁止改 hybrid limit/top_k 或过滤安全逻辑（除观测旁路写入）。
- 禁止在 `retriever_node` 写上下文检索属性（D22 分工）。

---

## Task T07 — retriever_node 写入知识库检索属性

**任务名称：** 知识库检索 span 写入 hit_count / hit_preview  

**计划依据：** Plan D5、D22；Spec AC-T4  

**依赖任务：** T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/search_node.py`
2. `代码/Multimodal_RAG/tests/test_langfuse_retriever_attrs.py`（新建）

**实施内容：**
- 在 `retriever_node` 得到命中后写入当前 span 的 `hit_count`/`hit_preview`（≤200）。
- 单测 mock 命中并断言属性。

**完成标准：**
- 单测通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_langfuse_retriever_attrs.py -q
```

**禁止扩展范围：**
- 禁止给知识库强制加 user 过滤。
- 禁止改检索算法。

---

## Task T08 — evaluate_node 写入评估分

**任务名称：** 评估 span 写入 evaluation_score  

**计划依据：** Plan D4；Spec AC-T5  

**依赖任务：** T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/evaluate_node.py`
2. `代码/Multimodal_RAG/tests/test_langfuse_evaluate_score.py`（新建）

**实施内容：**
- 评估节点在得到分数后写入当前 span：`evaluation_score`；多指标时同时写 `evaluation_scores` JSON 字符串。
- 单测：mock 评估结果，断言 recorder 属性（避免真实 ragas 网络）。

**完成标准：**
- 单测通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_langfuse_evaluate_score.py -q
```

**禁止扩展范围：**
- 禁止修改评估阈值或指标计算公式。
- 禁止为人审打 span。

---

## Task T09 — 图级 AC 组合单测（T1–T3 / S3 / P2）

**任务名称：** 用 mock tracer 覆盖主路径 AC 组合  

**计划依据：** Plan D17、D20、D23、D24、§6；Spec AC-T1、AC-T2、AC-T3、AC-S3、AC-P2  

**依赖任务：** T03、T04（建议 T05–T08 完成后执行）  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_langfuse_ac_combo.py`（新建）

**实施内容：**
- 不依赖实网 Langfuse：注入 MemoryRecorder / mock tracer。
- AC-T1：有效 tracer 下 start 后 `len(traces)==1`，名 `qa_request`。
- AC-T2：模拟执行 `process_input` + `first_chatbot` 或 `third_chatbot` wrap，断言同 trace_id。
- AC-T3：未调用 web wrap 则无 `web_search_node` span。
- AC-S3：开关 true/false 下同一 mock 业务函数返回一致。
- AC-P2：wrap 内抛错 → span error + 同 trace_id。

**完成标准：**
- `test_langfuse_ac_combo.py` 全部通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_langfuse_ac_combo.py -q
```

**禁止扩展范围：**
- 禁止本任务改生产代码（仅测试文件）。
- 禁止要求真实 Cloud 可达。

---

## Task T10 — CONFIG 与 .env.example 增量

**任务名称：** 文档化 Langfuse 开关、凭证与降级行为  

**计划依据：** Plan D1、D8、§4、§8；Spec US-3  

**依赖任务：** T02  

**允许修改的文件：**
1. `docs/CONFIG.md`
2. `代码/Multimodal_RAG/.env.example`

**实施内容：**
- 增补 `ENABLE_LANGFUSE`（默认 false、生产建议 true）、`LANGFUSE_*`、超时、降级说明、`[langfuse-degraded]`、不阻断问答。
- `.env.example` 占位行；无真实密钥。

**完成标准：**
- 文档与 example 含上述变量与降级说明。

**验证命令：**
```bash
rg -n "ENABLE_LANGFUSE|LANGFUSE_|langfuse-degraded" "docs/CONFIG.md" "代码/Multimodal_RAG/.env.example"
```

**禁止扩展范围：**
- 禁止写入成本看板/Prompt Management 等 OoS 冒充本能力必做。
- 禁止重写整份 CONFIG 无关章节大翻修（增量即可）。

---

## Task T11 — 全量子集回归

**任务名称：** 跑通本能力相关 pytest 门禁  

**计划依据：** Plan §8 DoD  

**依赖任务：** T01–T10  

**允许修改的文件：**
1. （无强制改文件；若回归失败仅允许回修**既有本能力文件**且单次仍 ≤3 个——若需改文件，按失败归属回到对应 Task 重开，本 Task 默认 0 文件）

**实施内容：**
- 执行下方验证命令；失败则按 SDD 分类回对应阶段（编码错误回该 Task 文件集修复）。

**完成标准：**
- 命令退出码 0。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_langfuse.py tests/test_langfuse_tracing.py tests/test_langfuse_search_context_attrs.py tests/test_langfuse_retriever_attrs.py tests/test_langfuse_evaluate_score.py tests/test_langfuse_ac_combo.py -q
```

**禁止扩展范围：**
- 禁止借回归之机改 OoS 功能。
- 禁止删除失败测试冒充通过。

---

## 总览与依赖图

```
T01 ──► T03 ─┬─► T04 ──► T05
T02 ──► T03  │
             ├─► T06
             ├─► T07
             ├─► T08
             └─► T09

T02 ──► T10
T01…T10 ──► T11
```

| Task | 主要 AC / 决策 | ≤3 文件 |
|------|----------------|---------|
| T01 | D6 依赖 | 1 |
| T02 | D8、S1/S2 配置 | 2 |
| T03 | tracing 核心、S1/S2/P1/P3 | 2 |
| T04 | CLI T1/T2 | 1 |
| T05 | Gradio B-6 | 1 |
| T06 | T4 上下文属性 | 2 |
| T07 | T4 知识库属性 | 2 |
| T08 | T5 评估分 | 2 |
| T09 | T1–T3/S3/P2 组合 | 1 |
| T10 | 文档 | 2 |
| T11 | DoD 回归 | 0 |

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-03-13 | 自 Plan v1.1.0 拆 T01–T11 |

---

**下一步（SDD）：** 按序 Implement T01→T11；失败按 Plan/宪法回退规则处理。
