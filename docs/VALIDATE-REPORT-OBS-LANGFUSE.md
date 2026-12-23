# 验证报告 — SPEC-OBS-LANGFUSE-001（Langfuse 基础 Trace / 问答主路径 Span）

| 项 | 内容 |
|----|------|
| Spec | `docs/spec-langfuse-trace.md` **v1.1.0**（Clarified） |
| Plan | `docs/plan-langfuse-trace.md` **v1.1.0**（Locked） |
| Tasks | `docs/tasks-langfuse-trace.md` **v1.0.0**（T01–T11） |
| 验证日期 | 2026-12-13 |
| 验证人 | AI Implement + 自动化执行（本报告含人工审查结论栏） |
| 范围声明 | **仅验收本 Spec**；「多轮研究 / 资料去重 / 证据冲突 / 计划修改研究态」等属其它能力线，见 §4 N/A |

---

## 1. 结论摘要

| 判定 | 说明 |
|------|------|
| **规格符合性** | **有条件通过（Conditional Pass）** |
| 自动化核心门禁 | hygiene ✅ · pytest **81 passed**（全量）· 本能力相关 **26** 条全绿 · mypy(langfuse_tracing/settings) ✅ |
| Spec 级 Fail | **B-1**：`process_input` **未**将 `input_type=only_image` 写入 span 属性（Plan §6.4 已锁定；Tasks 漏拆） |
| 阻塞合入项 | B-1 为边界项；主 AC（T1–T5、S1–S3、P1–P3）mock 证据齐 → **可 Conditional 合入**；清 Fail 须回 **Tasks → Implement** |
| 工具链缺口 | **ruff 未安装**（SKIP）；**无前端工程**（lint/Vitest/build/e2e = N/A）；真实 Langfuse Cloud **非**合入硬门禁（Plan D17） |

**合入建议：** 观测能力可按 Conditional Pass 合入；上线前补 B-1 Tasks+实现，并建议实网 Cloud 冒烟（§7）。

---

## 2. 全量自动化与工具链结果

| 检查项 | 命令 / 范围 | 结果 | 备注 |
|--------|-------------|------|------|
| 配置卫生 | `python scripts/check_config_hygiene.py` | **PASS** (exit 0) | CONFIG HYGIENE OK |
| 后端 pytest（全量 `tests/`） | `python -m pytest tests/ -q` | **PASS** **81 passed** | 1 warning（LangGraph deprecation） |
| 后端 pytest（本能力子集） | `-k langfuse` | **PASS** **26 passed** | settings + tracing + attrs + combo |
| 后端 ruff | `ruff check utils/langfuse_tracing.py …` | **SKIP** | 环境未安装 ruff |
| 后端 mypy | `mypy utils/langfuse_tracing.py utils/settings.py --ignore-missing-imports` | **PASS** | Success: no issues found in 2 source files |
| 前端 lint | — | **N/A** | 无独立前端包（Gradio 内嵌） |
| 前端 Vitest | — | **N/A** | 无 `package.json` / Vitest |
| 前端 build | — | **N/A** | 同上 |
| 端到端 E2E（浏览器） | — | **N/A / 未跑** | 无 Playwright；Cloud 实网见 §7 |
| 依赖锁定 | `grep langfuse 代码/requirements.txt` | **PASS** | `langfuse>=2.0.0,<4` |

静态探针（Validate 当日）：`workflow.py` / `workflow_gradio.py` 均含 `start_qa_trace` + 主路径 `wrap_node`；**不** wrap `human_approval`；`evaluation_score` / `hit_preview` / 脱敏 / `[langfuse-degraded]` / `NoOpTracer` / `resolve_user_id` 均存在 → `MANUAL_LANGFUSE_STATIC_OK`。

---

## 3. Spec 验收表（逐条 AC）

图例：✅ 通过 · ⚠️ 条件通过 · ❌ 未通过 · — 不适用

### 3.1 Trace 与 Span

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-T1** 启用且配置有效时有 root trace | `utils/langfuse_tracing.py` `LangfuseTracer.start_qa_trace`（名 `qa_request`，D13）；`graph/workflow.py` / `workflow_gradio.py` `start_qa_trace` | `test_t1_qa_request_trace`；`test_t1_valid_tracer_creates_trace` | ✅ | ✅ mock recorder `traces` 长度 +1；真实 Cloud 非门禁（D17）→ 上线前人工冒烟见 §7。 |
| **AC-T2** 输入处理 + 生成有 span 且同 trace | `wrap_node("process_input")` + chatbot wraps；D24 | `test_t2_process_and_generate_same_trace` | ✅ | ✅ span 同 `trace_id`；双入口源码均 wrap。 |
| **AC-T3** 未执行联网搜索无强制 span | `wrap_node("web_search_node")` 仅节点执行时开 span；路由未改 | `test_t3_no_web_span_when_not_called`；`test_workflow_sources_have_wrap_not_human` | ✅ | ✅ 未调用则无 `web_search_node` span；未为凑 span 改路由。 |
| **AC-T4** 检索执行则有可识别 span + 属性 | `tools.py` / `search_node.py` `set_span_attributes(hit_count/hit_preview)`；节点 wrap | `test_search_context_attrs_truncation_and_count`；`test_retriever_attrs`；源码接线测 | ✅ | ✅ 截断 ≤200；⚠️ 未对真实 Milvus/搜索后端做集成 span 断言。 |
| **AC-T5** 评估 span + evaluation_score | `graph/evaluate_node.py` `set_span_attributes({"evaluation_score": …})` | `test_evaluation_score_attribute`；`test_evaluate_node_source_wires_score` | ✅ | ✅ Clarified Q4 / Plan D4 已落实。 |

### 3.2 开关与降级

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-S1** 关闭观测问答可用、无对外 trace | Settings `enable_langfuse` 默认 false；`NoOpTracer` 不 `create_trace` | `test_defaults_off`；`test_s1_disabled_noop` | ✅ | ✅ `traces` 空、`external_creates==0`。 |
| **AC-S2** 开启缺配置不阻断 | `get_tracer` 缺钥 → NoOp + `[langfuse-degraded]` | `test_s2_missing_keys_degraded`；`test_empty_keys_none` | ✅ | ✅ 降级策略与 BR-6 / D2 / D9 一致。 |
| **AC-S3** 开/关不改业务语义 | 业务路径与观测解耦；mock 对比 | `test_s3_toggle_same_business_result` | ✅ | ✅ Plan D20 锁定 mock；全图实跑非本迭代硬门禁。 |

### 3.3 安全与可关联

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-P1** 观测无密钥明文 | `safe_span_attributes` / `redact_value`；错误摘要 `safe_error_message` | `test_p1_redacts_keys`；`test_wrap_node_records_span_and_error` | ✅ | ✅ 假 key / `api_key=` 不进属性与 error_summary。 |
| **AC-P2** 失败可关联且安全摘要 | `wrap_node` `status=error` + 同 `trace_id` | `test_p2_error_same_trace`；`test_wrap_node_records_span_and_error` | ✅ | ✅ |
| **AC-P3** 用户/会话可关联 | `resolve_user_id`；`session_id`←`thread_id` | `test_p3_user_id_priority`；`test_t1_valid_tracer_creates_trace` | ✅ | ✅ D3a 优先级；session 可串联。 |

### 3.4 边界与异常（挂钩）

| ID | 自动化/证据 | 结论 |
|----|-------------|------|
| **B-1** 仅图像 → span 反映 `input_type=only_image` | Plan 锁定属性；`process_input` **仅**写 state、**未** `set_span_attributes`；Tasks **无**对应任务 | ❌ **Fail** → 退 **Tasks**（见 §7） |
| **B-2** 人审中断恢复允许新 trace + 同 session | D21 不 wrap human；每次入口 `start_qa_trace`；`session_id`←`thread_id`；无双次调用单测 | ⚠️ 源码符合 D3；缺双次 start 同 session 单测 → Implement 可补 |
| B-3 极短失败 | 入口未 start 则无全套 span；end 失败降级 | ✅（设计+源码） |
| B-4 高频重复 | 每次请求一条 trace | ✅（设计） |
| B-5 限流/超时零重试 | `LANGFUSE_TIMEOUT_MS`；init/end 无重试环；失败 `[langfuse-degraded]` | ✅ 人工审查无 retry 循环 |
| B-6 CLI + Gradio | 双文件均 `start_qa_trace` + wrap 集合；`test_workflow_sources_have_wrap_not_human` | ✅ |
| E-1/E-2 认证/超时降级 | `get_tracer` / `end_qa_trace` catch → NoOp/告警 | ✅ |
| E-3 业务节点失败 | wrap 记 error 后重抛 | ✅（AC-P2） |
| E-4 开关非法视为关 | Settings 非法 bool → false | ✅ `test_illegal_bool_false` |

---

## 4. 用户清单交叉检查（相对本 Spec）

| 检查主题 | 与本 Spec 关系 | 结果 | 说明 |
|----------|----------------|------|------|
| 任务中断 / 恢复 | **B-2 / Clarify Q3**：允许新 trace + session 串联；**不**要求同 trace | ⚠️ | 人审不 wrap（D21）；session 字段已接；缺双次调用单测 |
| 证据不足 | 本 Spec 无「研究证据」概念 | — N/A | 对应形态：缺钥/后端失败 → 降级 + 可区分日志 |
| 资料冲突 / 去重 | Out-of-Scope | — N/A | |
| 多轮研究 | Out-of-Scope | — N/A | |
| 计划修改留痕 | 过程文档 | ✅ | Plan v1.0→1.1 关分叉；Spec Clarify Q1–Q5；本报告 |
| 证据追溯 | AC→文件→测试 | ✅ | 见 §3；B-1 暴露 Tasks 漏拆 |
| 冲突处理 | Plan Locked | ✅ | Validate 未发现 Spec↔Plan 新矛盾；发现 **Plan↔Tasks/实现** 缺口（B-1） |
| 并发限制 / 循环上限 | Out-of-Scope | — N/A | 未改 top_k / 评估阈值 / 路由 |
| 过程留痕 | 文档链 | ✅ | Spec → Plan → Tasks → Implement → Validate |
| 安全控制（观测脱敏） | AC-P1 / BR-7 | ✅ | 密钥模式脱敏；检索预览截断 |
| 报告生成条件 | Out-of-Scope | — N/A | |
| 状态转移 | 非本 Spec 状态机；观测旁路 | — N/A | 业务图状态未因观测改变 |
| 报告生成 | Out-of-Scope | — N/A | |

**未通过且需退阶段的项：** B-1 → **Tasks**（再 Implement）。  
**条件通过项退阶建议：** B-2 补测 / Cloud 冒烟 → **Implement** 或人工；**不回** Clarify / Plan。

---

## 5. 人工审查专项

| 审查点 | 结论 | 备注 |
|--------|------|------|
| 观测开关默认关 | ✅ | Settings + CONFIG 生产建议开 |
| 降级不阻断问答 | ✅ | NoOp + `[langfuse-degraded]`；end/flush 失败吞掉 |
| 打点唯一路径 wrap_node | ✅ | 无 CallbackHandler 主路径 |
| 人审不打 span | ✅ | 双 workflow 源码确认 |
| 双入口覆盖 | ✅ | CLI + Gradio |
| 检索预览 ≤200 | ✅ | truncate + 单测 |
| 评估分写入 | ✅ | `evaluation_score` |
| 零重试 / 超时上限 | ✅ | timeout 传入 SDK；代码无重试环 |
| 仅图像 input_type → span | ❌ | state 有 `only_image`，span 属性未写 |
| 状态转移 / 并发 / 循环 / 报告生成 | — | 非本 Spec；未引入新并发原语或改循环上限 |
| 安全：观测面脱敏 | ✅ | 见 AC-P1 |

---

## 6. 合并记录

| 字段 | 内容 |
|------|------|
| 变更集主题 | P0：Langfuse 基础 trace（问答主路径节点 span） |
| 主要路径 | `utils/langfuse_tracing.py`、`utils/settings.py`、`graph/workflow.py`、`graph/workflow_gradio.py`、`graph/tools.py`、`graph/search_node.py`、`graph/evaluate_node.py`、`docs/CONFIG.md`、`.env.example`、`代码/requirements.txt`、`tests/test_settings_langfuse.py`、`tests/test_langfuse_*.py` |
| 对应 Tasks | T01–T11 |
| 验证门禁 | hygiene ✅ · pytest 81 ✅ · langfuse 子集 26 ✅ · mypy ✅ · ruff SKIP · 前端 N/A |
| 合并决议 | **建议合并（Conditional Pass）**；合并后跟进：B-1 Tasks+实现、Cloud 实网冒烟、CI 安装 ruff |
| 回退指引 | B-1 Fail：回 **Tasks** 增补任务 → **Implement**；**不改** Spec/Plan（Plan 已正确锁定） |

---

## 7. 未通过 / 条件通过 → 退阶矩阵

| 项 | 状态 | 退回阶段 | 待改文档/产物 |
|----|------|----------|----------------|
| **B-1** `input_type=only_image` 写入 process_input span | ❌ | **Tasks** → 再 **Implement** | 增补 `docs/tasks-langfuse-trace.md`（允许改 `workflow.py`/`workflow_gradio.py` + 单测）；实现 `set_span_attributes({"input_type": …})`；**不改** Spec/Plan |
| B-2 双次 start 同 session 单测 | ⚠️ | **Implement**（可选） | 可增测；不改 Spec/Plan/Tasks 亦可人工签收 |
| AC-T4 真实检索后端集成 | ⚠️ | **Implement** | 可选集成测；不改 Spec/Plan |
| 真实 Langfuse Cloud 冒烟 | ⚠️ | 人工 / Implement | Plan D17：非合入硬门禁；CONFIG 可勾选 |
| ruff 全量 | SKIP | 工程环境 | 安装 ruff 后纳入 CI |
| 前端 Vitest/build/e2e | N/A | — | 无前端工程；不退阶段 |
| 中断恢复（研究态）/ 资料冲突 / 去重 / 多轮研究 | N/A | — | 其它 Spec；不退本规格 |
| Spec 主 AC（T/S/P）Fail | 无 | — | — |

---

## 8. 检查清单（用户要求项对照）

| 检查 | 结果 |
|------|------|
| 是否检查任务中断、恢复、证据不足、资料冲突、并发限制、循环上限和过程留痕 | **已检查**：中断/恢复按 B-2 审查；其余对本 Spec 为 N/A 并记入 §4；过程留痕 ✅ |
| 未通过项是否明确标注退回阶段和待修改文档 | **是**：§7；B-1 → Tasks→Implement，待改 Tasks 与双 workflow |
| 验收表是否为每条 AC 填写实现文件、测试名称、运行结果和人工审查结论 | **是**：§3 |
| 后端 pytest、ruff、mypy，前端 lint、Vitest、build 和 E2E 是否全部有结果记录 | **是**：§2（ruff=SKIP；前端四项=N/A） |

---

## 9. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-13 | 首版 Validate + 合并记录；对照 Spec v1.1.0 全 AC；记录 B-1 Fail→Tasks |

---

**签署栏（人工）**

| 角色 | 姓名 | 日期 | 意见 |
|------|------|------|------|
| 实现方 | AI | 2026-12-13 | Conditional Pass；B-1 须回 Tasks 后补齐再申 Full Pass |
| 审查方 | （待填） | | |
