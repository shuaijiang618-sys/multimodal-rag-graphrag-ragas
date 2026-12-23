# Tasks：Langfuse 成本/质量看板与反馈闭环

| 项 | 内容 |
|----|------|
| 任务清单 ID | TASKS-OBS-LANGFUSE-COST-QUALITY-FEEDBACK-001 |
| 版本 | **1.0.1** |
| 对应 Plan | `docs/plan-langfuse-cost-quality-feedback.md` **v1.0.1（Locked）** |
| 对应 Spec | `docs/spec-langfuse-cost-quality-feedback.md` **v1.1.0（Clarified）** |
| 约定 | 每任务 **≤3 个文件**；仅实现 Plan 已写方案；禁止 `cost_usd` / Prompt A/B / 自建 BI / `client.score`；不改评估 0.7 路由语义；不把 `human_approval` 改为 `wrap_node`；不覆盖其它 `docs/tasks*.md` |
| 路径前缀 | 代码相对 `代码/Multimodal_RAG/`；文档相对仓库 `docs/`；`.env.example` 在包根 |

**执行顺序：** 按 Task ID 数字序；有依赖须先完成依赖。

**阶段对照：** T01→P1；T02→P2；T03→P3；T04→P4；T05→P5；T06→P6。

---

## Task T01 — extract_token_usage + record_human_feedback

**任务名称：** 扩展 tracing：用量解析、MemoryRecorder.feedbacks、人审反馈 API  

**计划依据：** Plan D2、D8、D10、D11、D16、D19、D20；Spec AC-U1、AC-U2、AC-F1、AC-G1  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/langfuse_tracing.py`
2. `代码/Multimodal_RAG/tests/test_obs_extract_feedback.py`（新建）

**实施内容：**
- 实现 `extract_token_usage(result) -> tuple[int,int] | None`，解析优先级严格按 D2：① `usage_metadata.input_tokens/output_tokens` → ② `response_metadata.token_usage.prompt_tokens/completion_tokens` → ③ `response_metadata.usage` 同名字段；否则 `None`。
- `MemoryRecorder` 增加 `feedbacks: list[dict]`（默认 `[]`）。
- `NoOpTracer` / `LangfuseTracer` 构造保证 `self.recorder` 非空（缺省 `MemoryRecorder()`）。
- 实现 `record_human_feedback(decision)`：按 D8（规范化、append 到 `_active_tracer.get().recorder.feedbacks`、无 active 则安静返回、异常 `[langfuse-degraded]` 不抛）；**禁止** `client.score`（D11）。
- 单测：三条解析路径（至少覆盖 D20 路径②与无 usage→None）；feedback 写入含 `trace_id`/`decision`/`name=human_review`；模拟 recorder.append 抛错不抛穿；源码/AST 断言无 `client.score` 调用。

**完成标准：**
- 上述单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_obs_extract_feedback.py -q
```

**禁止扩展范围：**
- 禁止改 `my_llm` / `human_approval` / `evaluate_node`（留给后续 Task）。
- 禁止引入 `cost_usd`。

---

## Task T02 — invoke_llm_resilient 挂载用量

**任务名称：** LLM 调用成功后写入 tokens_in/tokens_out  

**计划依据：** Plan D4、D5；Spec AC-U1、AC-U2  

**依赖任务：** T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/my_llm.py`
2. `代码/Multimodal_RAG/tests/test_obs_usage_invoke.py`（新建）

**实施内容：**
- `invoke_llm_resilient`：`resilient_call` 成功返回后 `extract_token_usage`；非 None 则 `set_span_attributes({"tokens_in", "tokens_out"})`；提取/写属性异常 → `[langfuse-degraded]`，仍返回原结果。
- 单测：在 active span 下 Fake 返回带 `token_usage` 的对象 → 当前 span.attributes 含 tokens；无 usage → 不写且返回成功；无 span 时调用不抛。

**完成标准：**
- AC-U1/U2 单测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_obs_usage_invoke.py -q
```

**禁止扩展范围：**
- 禁止改其它 LLM 工厂逻辑/默认模型。
- 禁止在 chatbot 节点重复打点用量。

---

## Task T03 — evaluation_score 派生 quality_below_threshold

**任务名称：** 评估观测增加 quality_below_threshold  

**计划依据：** Plan D6、D7；Spec AC-Q1、Q4  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/evaluate_node.py`
2. `代码/Multimodal_RAG/tests/test_obs_quality_threshold.py`（新建）

**实施内容：**
- 在现有 `set_span_attributes({"evaluation_score": score_f})` 同处**必须**增加 `quality_below_threshold: score_f < 0.7`（常量 0.7）。
- **不**改 `route_human_node` / 阈值配置。
- 单测：score=0.6 → True；score=0.7 → False；仍含 `evaluation_score`。

**完成标准：**
- AC-Q1 相关单测绿；既有 evaluate/langfuse 测不破。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_obs_quality_threshold.py tests/test_langfuse_evaluate_score.py -q
```

**禁止扩展范围：**
- 禁止新增 `QUALITY_LOW_SCORE` env。
- 禁止改人审路由条件。

---

## Task T04 — human_approval 挂载反馈

**任务名称：** 人审决策生效时写入 record_human_feedback  

**计划依据：** Plan D9；Spec AC-F1  

**依赖任务：** T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/qa_graph.py`
2. `代码/Multimodal_RAG/tests/test_obs_human_feedback_wire.py`（新建）

**实施内容：**
- `human_approval`：读取 `human_answer` 后调用 `record_human_feedback(str(...))`；**不**改为 `wrap_node`。
- 源码门禁：`human_approval` 函数体内含 `record_human_feedback`；`wrap_node("human_approval"` **不**出现。
- 单测：注入 NoOpTracer+recorder 并 `start_qa_trace` 后直接调用 `human_approval({"human_answer":"approve"})` → `recorder.feedbacks` 含 decision=`approve`。

**完成标准：**
- 挂载门禁与行为单测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_obs_human_feedback_wire.py -q
```

**禁止扩展范围：**
- 禁止改 interrupt_before 列表。
- 禁止调用 client.score。

---

## Task T05 — CONFIG 文档化看板指标

**任务名称：** 文档化成本/质量看板最小集合  

**计划依据：** Plan D12、D13、D18；Spec AC-D1  

**依赖任务：** 无  

**允许修改的文件：**
1. `docs/CONFIG.md`
2. `代码/Multimodal_RAG/.env.example`
3. `代码/Multimodal_RAG/tests/test_obs_dashboard_doc.py`（新建）

**实施内容：**
- CONFIG「Langfuse 观测」增补成本/质量看板：五类指标、字段名、`quality_below_threshold`、低分=0.7、延迟看 span、Fake 硬门禁、无 cost_usd。
- `.env.example` Langfuse 段**必须**一行注释含 `成本/质量看板` 或 `tokens_in`；**不**新增看板专用变量。
- 文档 rg 单测。

**完成标准：**
- 文档门禁绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_obs_dashboard_doc.py -q
```

**禁止扩展范围：**
- 禁止新建 HTML/Markdown 看板页。
- 禁止改其它无关配置语义。

---

## Task T06 — 并存门禁与全量回归

**任务名称：** AC-P1/P2 + 组合断言 + 全量 pytest  

**计划依据：** Plan D14、D15、§8 DoD；Spec AC-P1、AC-P2、AC-G1  

**依赖任务：** T02、T03、T04、T05  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_obs_coexist_gates.py`（新建）
2. `代码/Multimodal_RAG/tests/test_obs_ac_combo.py`（新建）

**实施内容：**
- 并存（D15）：`interrupt_before`+`human_approval`、`0.7`、`assert_readable_path`、`admit_or_reject`、`run_tool`、`golden_set.json` 存在、`GRAPHRAG_ENABLED` 默认 false（settings）。
- combo：extract+invoke 用量；feedback 记录；evaluate 含 quality_below_threshold；CONFIG 关键字。
- 本 Task 两个测试文件用 AST 断言**不得** `import langfuse`（硬门禁离线，D14）。
- 全量 `pytest`；失败仅在本清单允许文件内修，否则停并上报。

**完成标准：**
- 门禁绿；全量 pytest 绿；DoD 可勾。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_obs_coexist_gates.py tests/test_obs_ac_combo.py -q && python -m pytest -q
```

**禁止扩展范围：**
- 禁止实网 Langfuse 硬门禁。
- 禁止削弱 Jail/人审/黄金集。
- 禁止无关重构。

---

## 任务总表

| Task | 名称摘要 | 依赖 | 主 AC |
|------|----------|------|-------|
| T01 | extract + feedback API | — | U/F/G |
| T02 | invoke 挂载用量 | T01 | U1/U2 |
| T03 | quality_below_threshold | — | Q1 |
| T04 | human_approval 挂载 | T01 | F1 |
| T05 | CONFIG 看板文档 | — | D1 |
| T06 | 并存+全量 | T02–T05 | P1–P2、DoD |

| Spec AC | 覆盖 Task |
|---------|-----------|
| AC-U1 | T01、T02、T06 |
| AC-U2 | T01、T02 |
| AC-Q1 | T03、T06 |
| AC-F1 | T01、T04、T06 |
| AC-D1 | T05 |
| AC-G1 | T01、T06 |
| AC-P1/P2 | T06 |

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 按 Plan v1.0.1 P1–P6 拆 T01–T06；每任务 ≤3 文件 |
| 1.0.1 | 2026-12-14 | 三项检查：锁死 T06 AST 禁 `import langfuse` |

---

## 三项检查结论（v1.0.1）

| # | 检查 | 结果 |
|---|------|------|
| 1 | 每项含计划依据 / 依赖 / 文件范围 / 完成标准 / 验证命令 | **通过**（T01–T06；另有任务名称、实施内容、禁止扩展；每项 ≤3 文件） |
| 2 | 依赖有向无环 | **通过**（见下 DAG） |
| 3 | 技术方案可追溯 Spec/Plan | **通过**（均映射 Plan D* / Spec AC；无 Plan 外方案） |

```
T01 ──┬──► T02 ──┐
      │          │
      └──► T04 ──┼──► T06
T03 ─────────────┤
T05 ─────────────┘
```

| Task | 主要 Plan/Spec 依据 |
|------|---------------------|
| T01 | D2/D8/D10/D11；AC-U*/F1/G1 |
| T02 | D4/D5；AC-U1/U2 |
| T03 | D6/D7；AC-Q1 |
| T04 | D9；AC-F1 |
| T05 | D12/D13/D18；AC-D1 |
| T06 | D14/D15；AC-P*/G1 |

---

**下一步（SDD）：** Implement / Validate **Pass** — `docs/VALIDATE-langfuse-cost-quality-feedback.md`。
