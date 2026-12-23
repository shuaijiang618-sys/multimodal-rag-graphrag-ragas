# Plan：Langfuse 成本/质量看板与反馈闭环

| 项 | 内容 |
|----|------|
| 计划 ID | PLAN-OBS-LANGFUSE-COST-QUALITY-FEEDBACK-001 |
| 版本 | **1.0.1** |
| 状态 | **Locked**（设计决策已拍板，可拆 Tasks） |
| 日期 | 2026-12-14 |
| 对应 Spec | `docs/spec-langfuse-cost-quality-feedback.md` **v1.1.0**（Clarified） |
| 宪法引用 | `docs/constitution.md` §2.5、§4.5 |
| 前置依赖 | SPEC-OBS-LANGFUSE-001 已落地（`utils/langfuse_tracing.py`、`wrap_node`、`evaluation_score`）；人审 `human_approval`；`invoke_llm_resilient` |
| SDD 约束 | **不修改** Spec AC；不覆盖基础 Trace Plan 的 root/span 最低集合；**不改**评估 0.7、人审 interrupt、Jail、限流、Egress、租户、黄金集、GraphRAG 默认 false |
| 修订说明 | v1.0.1：三项验证锁死 D7/D8/D10/D11/D13；v1.0.0 Locked |

> **For agentic workers:** Implement via Tasks；每任务 ≤3 文件。禁止重开 `cost_usd` / Prompt A/B / 自建 BI 页。

**Goal:** 生成 span 可写 `tokens_in`/`tokens_out`；评估分可观测；人审决策生效即反馈打点；看板指标文档化；Fake 硬门禁；fail-open。

**Architecture:** 在既有 `set_span_attributes` / `MemoryRecorder` 上增强：LLM invoke 后提取用量；`human_approval` 调用 `record_human_feedback`；CONFIG 文档化看板最小集合。

**Tech Stack:** 现有 `langfuse_tracing` + pytest Fake/`MemoryRecorder`；**不**新增观测后端。

## Global Constraints

- 观测失败一律 `[langfuse-degraded]`，不阻断问答/人审。
- 硬门禁不连实网 Langfuse。
- 禁止密钥明文；不做 `cost_usd`。

---

## 0. 已拍板决策清单（Locked Decisions）

| ID | 决策 | 来源 |
|----|------|------|
| D1 | **不**新增 Settings 开关；沿用 `ENABLE_LANGFUSE`；关闭时不要求写用量/反馈增强字段 | Spec §3.5 |
| D2 | 新建纯函数 **`extract_token_usage(result) -> tuple[int,int] \| None`**（放 `utils/langfuse_tracing.py`）：从 AIMessage / 类 AIMessage 的 `response_metadata` / `usage_metadata` 解析；优先级唯一：① `usage_metadata.input_tokens`+`output_tokens` → ② `response_metadata.token_usage` 的 `prompt_tokens`+`completion_tokens` → ③ `response_metadata.usage` 的同名字段；均无 → **`None`**（跳过，不写属性） | Q1 / Q2 / AC-U1 / AC-U2 |
| D3 | **禁止**写 `cost_usd` 或单价配置 | Q3 |
| D4 | **唯一挂载点（用量）**：`my_llm.invoke_llm_resilient` 在 `resilient_call` **成功返回后**调用 `extract_token_usage`；若返回非 None 则 `set_span_attributes({"tokens_in": in, "tokens_out": out})`；提取/写属性异常 → `log.warning("[langfuse-degraded] …")` 并仍返回原 LLM 结果 | AC-U1 / AC-U2 / BR-1 |
| D5 | 无当前 span（`_current_span` 为空）时：`set_span_attributes` 本就 no-op；用量提取失败或 None **不得**影响 `invoke_llm_resilient` 返回值 | AC-U2 |
| D6 | **评估分**：保持 `graph/evaluate_node.py` 现有 `set_span_attributes({"evaluation_score": score_f})`；本迭代**不**新增第二阈值 env；文档写明低分 ≡ `evaluation_score < 0.7`（与 `route_human_node` 一致） | Q4 / AC-Q1 |
| D7 | 评估写入时**必须**同时写 `quality_below_threshold: bool` = `score_f < 0.7`（常量 **0.7**，非配置）；**不**改变路由逻辑 | AC-Q1 / Q4 |
| D8 | 新建 **`record_human_feedback(decision: str) -> None`**：① decision=`str(decision).strip().lower()`；② `tid=_current_trace_id.get() or "unknown"`；③ 向 **当前 active tracer 的 `recorder.feedbacks`** append `{trace_id: tid, decision, name: "human_review"}`（无 active tracer 则 no-op 记录但仍不抛）；④ **不**写 span attributes（人审无 wrap_node span，避免无 span 分叉）；⑤ 任意异常 → `[langfuse-degraded]`，**不抛穿** | Q5 / AC-F1 |
| D9 | **唯一挂载点（反馈）**：`human_approval` 在读取 `human_answer` 后调用 `record_human_feedback(...)`；**禁止**将 `human_approval` 改为 `wrap_node` | Q5 / AC-F1 |
| D10 | `MemoryRecorder` **必须**有 `feedbacks: list[dict] = []`；`NoOpTracer` / `LangfuseTracer` 构造时**必须**绑定非空 `self.recorder`（缺省 `MemoryRecorder()`）；`record_human_feedback` **只**经 `_active_tracer.get().recorder` 追加 | AC-F1 / AC-G1 |
| D11 | **本迭代禁止**调用 Langfuse `client.score` / 其它云反馈 API；硬门禁与实现真相源仅为 `recorder.feedbacks`（避免 SDK 形状分叉） | Q6 / AC-F1 / AC-G1 |
| D12 | CONFIG.md「Langfuse 观测」**必须**增补 **成本/质量看板**小节：§3.4 五类指标、`tokens_in`/`tokens_out`、`evaluation_score`、`quality_below_threshold`、`human_review` 反馈、低分=0.7、硬门禁=Fake、无 `cost_usd` | AC-D1 |
| D13 | `.env.example`：**不**新增看板专用变量；Langfuse 段**必须**增加一行注释，文案含 `成本/质量看板` 或 `tokens_in` 指向 CONFIG | AC-D1 |
| D14 | 硬门禁测试：`tests/test_obs_usage_feedback_*.py` 等使用 Fake LLM 返回带 usage 的对象 + MemoryRecorder；**禁止**实连 Langfuse Cloud | Q6 / AC-G1 |
| D15 | 并存门禁：`interrupt_before`+`human_approval`、`0.7`、`assert_readable_path`、`admit_or_reject`、`run_tool`、`golden_set.json`、`GRAPHRAG_ENABLED` 默认语义（settings 默认 false）均仍在 | AC-P1 / AC-P2 |
| D16 | 脱敏：用量字段仅为 int；decision 字符串经既有 `redact_value` 路径若走 attributes；**禁止**把 API key 写入 feedbacks | Spec US-4 |
| D17 | **不**实现 Prompt Management、版本 A/B、仓库内 HTML/Markdown 看板页（超出 CONFIG 文档） | Q7 / Q8 |
| D18 | 延迟指标：依赖既有 span 开闭时间语义（本迭代**不**强制新增 `duration_ms` 字段）；文档注明「延迟看 span 时长」 | Spec §3.4 |
| D19 | 降级前缀保持 **`[langfuse-degraded]`**（不另造 `[obs-cost]`） | 并存基础 Spec |
| D20 | Fake LLM 消息形状（单测唯一）：带 `response_metadata={"token_usage": {"prompt_tokens": N, "completion_tokens": M}}` 的简单 namespace/对象即可被 D2 路径②解析 | AC-U1 |

---

## 0.1 架构师速览（≤5 分钟）

| 项 | 一句话 |
|----|--------|
| 用量 | `invoke_llm_resilient` → extract → `tokens_in/out` |
| 质量 | `evaluation_score` + 派生 `quality_below_threshold`（0.7） |
| 反馈 | `human_approval` → `record_human_feedback` |
| 看板 | CONFIG 文档五类指标 |
| 硬门禁 | MemoryRecorder + Fake，无实网 |

---

## 1. 目标与非目标

### 1.1 目标

用量/评估/人审反馈可测入观测；看板指标文档化；fail-open。

### 1.2 非目标

`cost_usd`；Prompt A/B；自建 BI；重建基础 span；改 0.7/人审流程。

---

## 2. 技术选型（全部已锁定）

| 决策 | 选型（终稿） | 理由 |
|------|----------------|------|
| 用量挂载 | `invoke_llm_resilient` 一处 | 覆盖所有生成节点 span |
| 反馈挂载 | `human_approval` 内打点 | 决策生效时；不 wrap 人审 |
| 测试 | MemoryRecorder.feedbacks + Fake usage | Q6 |
| 文档 | CONFIG.md | Q8=Out 自建页 |

**明确不引入：** 第二套观测 SDK、单价表、看板前端。

---

## 3. 架构

```
wrap_node(chatbot) span ──┐
invoke_llm_resilient ──────┼─ extract_token_usage → set_span_attributes(tokens_*)
                           ┘

evaluate_node → evaluation_score + quality_below_threshold

interrupt → human_answer 写入 → human_approval()
                → record_human_feedback(decision) → active_tracer.recorder.feedbacks
```

### 3.1 模块

| 路径 | 职责 |
|------|------|
| `utils/langfuse_tracing.py` | extract / record_feedback / MemoryRecorder.feedbacks |
| `my_llm.py` | invoke 后写用量 |
| `graph/evaluate_node.py` | 派生 quality_below_threshold |
| `graph/qa_graph.py` | human_approval 打点 |
| `docs/CONFIG.md` | 看板文档 |
| `tests/test_obs_*.py` | AC |

---

## 4. 配置

无新增必选 env。看板行为随 `ENABLE_LANGFUSE`：关闭则无强制增强字段；开启时按 D4/D8 写入（NoOp 下仍可测 MemoryRecorder）。

---

## 5. 逐条验收标准覆盖

| Spec AC | 设计（终稿） | 验证方式 |
|---------|--------------|----------|
| **AC-U1** | D2/D4/D20：Fake 带 token_usage → span.attributes 含 tokens_in/out | **单测** |
| **AC-U2** | D2/D5：无 usage → 不写字段；invoke 仍返回 | **单测** |
| **AC-Q1** | D6/D7：evaluation_score + quality_below_threshold | **单测**（可复用/增强既有 evaluate 测） |
| **AC-F1** | D8/D9/D10/D11：feedbacks 含 decision+trace_id；无 client.score；打点抛错不阻断 | **单测** |
| **AC-D1** | D12/D13：CONFIG 含五类指标与字段名 | **文档门禁测** |
| **AC-G1** | D14：测试无实网 Langfuse | **离线 pytest** |
| **AC-P1/P2** | D15：并存源码门禁 | **并存测** |

---

## 6. 实施阶段（供 Tasks 拆分）

| 阶段 | 内容 | AC |
|------|------|-----|
| P1 | extract_token_usage + MemoryRecorder.feedbacks + record_human_feedback | U/F/G |
| P2 | invoke_llm_resilient 挂载用量 | U1/U2 |
| P3 | evaluate_node 派生 quality_below_threshold | Q1 |
| P4 | human_approval 挂载反馈 | F1 |
| P5 | CONFIG 文档 | D1 |
| P6 | 并存 + 全量 pytest | P1/P2/DoD |

---

## 7. 风险与缓解

| 风险 | 缓解 |
|------|------|
| 不同供应商 metadata 形状不一 | D2 三级解析；失败跳过 |
| 人审无 active trace | feedbacks.trace_id 允许 `unknown`；仍记录 decision |
| 与「不 wrap human_approval」冲突 | D9 显式不 wrap，仅函数内打点 |

---

## 8. Definition of Done

- [ ] §5 每条 AC 有自动化证据  
- [ ] 全量 pytest 绿  
- [ ] CONFIG 已文档化看板最小集合  
- [ ] 未引入 cost_usd / BI 页 / Prompt A/B  

---

## 9. 三项验证（Plan 自检）

| # | 检查 | 结果 | 说明 |
|---|------|------|------|
| 1 | Spec 每条 AC 在 Plan 有对应终稿设计 | **通过** | 见 §5 / §9.1 |
| 2 | 无「待定」/并行可选方案 | **通过（v1.0.1）** | 已锁死 D7 必写派生字段、D11 禁 client.score、D13 必加注释 |
| 3 | 任意两决策无矛盾 | **通过（v1.0.1）** | D8 不再依赖人审 span；与 D9「不 wrap 人审」一致；D4 与 D1 兼容（无 span 则 attributes no-op） |

### 9.1 AC ↔ 设计

| Spec AC | Plan | 状态 |
|---------|------|------|
| AC-U1 | D2, D4, D20 | 覆盖 |
| AC-U2 | D2, D5 | 覆盖 |
| AC-Q1 | D6, D7 | 覆盖 |
| AC-F1 | D8, D9, D10, D11 | 覆盖 |
| AC-D1 | D12, D13 | 覆盖 |
| AC-G1 | D14, D11 | 覆盖 |
| AC-P1 / AC-P2 | D15 | 覆盖 |

### 9.2 v1.0.0 → v1.0.1 已消除

| 问题 | 处置 |
|------|------|
| D7「可选」派生字段 | **必须**写 `quality_below_threshold` |
| D8 同时写 span attributes（人审无 span） | 改为**仅** `recorder.feedbacks` |
| D11 `client.score`「若可用则尝试」 | **禁止**云 score；仅 feedbacks |
| D13「可加」注释 | **必须**加一行指向看板 |

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 Locked |
| 1.0.1 | 2026-12-14 | 三项验证：锁死 D7/D8/D10/D11/D13 |

---

**SDD 状态：** Implement / Validate **Pass** — 见 `docs/VALIDATE-langfuse-cost-quality-feedback.md`。
