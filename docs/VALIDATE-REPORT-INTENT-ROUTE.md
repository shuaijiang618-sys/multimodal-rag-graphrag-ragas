# 验证报告 — SPEC-INTENT-ROUTE-001（Intent 节点 + 意图路由表）

| 项 | 内容 |
|----|------|
| Spec | `docs/spec-intent-routing.md` **v1.1.0**（Clarified） |
| Plan | `docs/plan-intent-routing.md` **v1.1.0**（Locked） |
| Tasks | `docs/tasks-intent-routing.md` **v1.0.1**（T01–T12 Implement 完成） |
| 验证日期 | 2026-12-14 |
| 验证人 | AI Implement + 自动化执行（本报告含人工审查结论栏） |
| 范围声明 | **仅验收本 Spec**；「多轮研究 / 资料去重 / 证据冲突 / 报告生成」等属其它能力线，见 §4 N/A。人审中断恢复属 Checkpointer Spec，本 Spec 只要求 **不破坏** `interrupt_before` 与「恢复后新一轮重新意图判定」（B-8）。 |

---

## 1. 结论摘要

| 判定 | 说明 |
|------|------|
| **规格符合性** | **有条件通过（Conditional Pass）** |
| 自动化核心门禁 | pytest 全量 **152 passed** · 意图相关 **45 passed** · 双入口源码门禁 ✅ |
| Spec 级 Fail | **无** |
| 条件通过项 | 真实 LLM 意图冒烟未跑（Plan D21：非合入硬门禁）；CLI/Gradio 实机同输入对照未跑；B-1 空输入依赖既有入口非法提示、本迭代未增专用测 |
| 工具链缺口 | **ruff**：Validate 当日环境探测命令多次 Abort，记 **SKIP（未在本机确认安装）**；**mypy**：同，记 **SKIP**；**无前端工程**（lint/Vitest/build/e2e = N/A） |

**合入建议：** 可按 Conditional Pass 合入；上线前按 CONFIG §1.4 做一次真实 LLM 意图冒烟（非门禁）。条件项回 **Implement**/人工，**不回** Clarify/Plan/Tasks。

---

## 2. 全量自动化与工具链结果

| 检查项 | 命令 / 范围 | 结果 | 备注 |
|--------|-------------|------|------|
| 后端 pytest（全量） | `python -m pytest tests/ -q` | **PASS** **152 passed** | 2026-12-14；1 warning（LangGraph） |
| 后端 pytest（本能力） | `tests/test_settings_intent.py` + `tests/test_intent_*.py` | **PASS** **45 passed** | settings/state/table/route/node/reply/dual/ac |
| 配置卫生 | `python scripts/check_config_hygiene.py` | **SKIP** | Validate 当日探测 shell Abort；CONFIG/.env 已人工 grep 含 INTENT_* |
| 后端 ruff | `ruff check graph/intent_*.py graph/all_router.py …` | **SKIP** | 环境未确认 / 探测 Abort |
| 后端 mypy | `mypy graph/intent_*.py graph/all_router.py --ignore-missing-imports` | **SKIP** | 同上 |
| 前端 lint | — | **N/A** | 无独立前端包 |
| 前端 Vitest | — | **N/A** | 无 `package.json` |
| 前端 build | — | **N/A** | 同上 |
| 端到端 E2E | — | **N/A / 未跑** | 无 Playwright；实 LLM 冒烟非硬门禁（D21） |

静态探针（Validate 当日，源码审查）：

- 双入口均有 `process_input → intent_node → route_by_intent`；**无** `add_conditional_edges('process_input', route_only_image` → `MANUAL_INTENT_STATIC_OK`
- 双入口保留 `interrupt_before=['human_approval']`
- `INTENT_ROUTE_TABLE` 六键；CONFIG §1.4 + `.env.example` 含 `INTENT_*` 与「联网未启用」

---

## 3. Spec 验收表（逐条 AC）

图例：✅ 通过 · ⚠️ 条件通过 · ❌ 未通过 · — 不适用

### 3.1 Intent 判定

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-I1** 主路径必经意图判定 | `graph/workflow.py` / `workflow_gradio.py`：`process_input→intent_node`；`graph/intent_node.py` | `test_intent_dual_entry_source`；`test_i1_i2_state_after_fake`；`test_mini_graph_short_path_end` | ✅ | ✅ 无旁路旧 `route_only_image` 主分流；⚠️ 实 LLM 非门禁 |
| **AC-I2** 意图写入状态可区分 | `graph/my_state.py` 字段；`intent_node` 写 `intent`/`intent_confidence`/`intent_slots`/`intent_routed` | `test_intent_state_fields`；`test_i1_i2_state_after_fake`；`test_fake_success_writes_state` | ✅ | ✅ |
| **AC-I3** 低置信 → 澄清、不硬检索 | `resolve_routed_intent` + `route_by_intent` → `clarify_node`；短路径无 retriever | `test_i3_low_confidence_clarify`；`test_route_low_confidence_clarify_node` | ✅ | ✅ 运算符 `<` / `>=` 符合 B-4 |

### 3.2 路由表行为

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-R1** chitchat 不强制检索 | `intent_reply_nodes.chitchat_node` 固定模板；表→`chitchat_node`→END | `test_r1_chitchat_short_path_message`；`test_reply_nodes_do_not_import_retriever` | ✅ | ✅ |
| **AC-R2** kb_qa → 检索增强路径 | 表→`first_chatbot`；Prompt 已削弱「必须调用」 | `test_r2_kb_qa_to_first_chatbot` | ✅ | ✅ 路由不依赖 Prompt；⚠️ 实链路检索未冒烟 |
| **AC-R3** clarify 反问 | `clarify_node` 以 `？` 结尾 | `test_r3_clarify_question_mark`；`test_clarify_ends_with_question_mark` | ✅ | ✅ |
| **AC-R4** refuse 不检索 | 固定拒答全文；→END | `test_r4_refuse_no_retrieval_text`；`test_refuse_fixed_full_text` | ✅ | ✅ |
| **AC-R5** web_fallback 受开关 | `route_by_intent` D12；`web_disabled_node` 含「联网未启用」 | `test_r5_web_disabled_and_enabled`；`test_route_web_fallback_*` | ✅ | ✅ |
| **AC-R6** 仅图像 → image_search | `intent_node` only_image 短接；→`retriever_node` | `test_r6_only_image_to_retriever`；`test_only_image_short_circuit_no_classifier` | ✅ | ✅ |
| **AC-R7** 显式可审查路由表 | `graph/intent_route_table.py`；CONFIG §1.4 | `test_intent_route_table`；文档审查 | ✅ | ✅ |
| **AC-R8** multi_hop → kb_qa | `normalize_intent` | `test_r8_multi_hop_normalize`；`test_route_multi_hop_to_first_chatbot` | ✅ | ✅ |

### 3.3 一致性与配置

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-S1** CLI/Gradio 一致 | 双 workflow 同源节点/边 | `test_intent_dual_entry_source` | ✅ | ✅ 源码门禁；⚠️ 两端实机同输入未跑 |
| **AC-S2** 阈值可外置默认 0.65 | Settings `INTENT_*`；非法回退 + `[intent-config]` | `test_settings_intent`；`test_i3_*` | ✅ | ✅ |

### 3.4 失败可感知

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-P1** 判定失败 → 澄清 + 日志 | `intent_node` catch → clarify@0；`[intent-degraded]` | `test_p1_degraded`；`test_fake_error_degrades` | ✅ | ✅ 非静默 kb_qa |
| **AC-P2** 未知意图 → 澄清 | 未知→clarify@0 | `test_p2_unknown_intent`；`test_route_unknown_clarify_node` | ✅ | ✅ |

### 3.5 边界与异常（挂钩）

| ID | 自动化/证据 | 结论 |
|----|-------------|------|
| B-1 空文本无图 | 依赖既有 `process_input`/`InvalidInputError`；本 Spec 未单开测 | ⚠️ 条件：既有入口；未新增专用测 |
| B-2 仅图像 | AC-R6 | ✅ |
| B-3 多意图取最高置信 | `_parse_intent_payload` 列表 max；Fake 路径未单开列表测 | ⚠️ 源码有；缺专用单测 |
| B-4 等于阈值走原意图 | `test_resolve_ge_threshold_keeps` | ✅ |
| B-5 联网关 | AC-R5 | ✅ |
| B-6 multi_hop | AC-R8 | ✅ |
| B-7 观测关 | wrap_node NoOp；行为不依赖 Langfuse | ✅（源码/并存） |
| B-8 人审恢复后新一轮 | 每轮仍经 `intent_node`；未改 interrupt | ✅ 结构保证；⚠️ 未做人审+新输入集成测 |
| B-9 ops_ingest→refuse | `normalize_intent` + refuse 文案 | ✅（normalize 单测 + R4） |
| E-1 超时 | `INTENT_TIMEOUT_MS` + ThreadPool；失败→P1 | ⚠️ 超时路径靠异常降级；未单测真实超时 |
| E-2 缺字段 | 解析失败→P1 | ✅ 走 degrade |
| E-3 非法阈值 | settings 回退 0.65 | ✅ |
| E-4 表缺映射 | 表静态完整；未知→clarify | ✅ |
| E-5 拒答生成失败 | 固定模板无 LLM | ✅ |

---

## 4. 用户清单交叉检查（相对本 Spec）

| 检查主题 | 与本 Spec 关系 | 结果 | 说明 |
|----------|----------------|------|------|
| 任务中断 / 恢复 | 不改 Checkpointer；保留 `interrupt_before`；B-8 新一轮重判 | ✅ / ⚠️ | 结构 ✅；人审后新输入集成 ⚠️ |
| 证据不足 | 无「研究证据」；对应判定失败/未知→澄清 | ✅ | AC-P1/P2 |
| 资料冲突 / 去重 | Out-of-Scope | — N/A | |
| 多轮研究 / 计划修改（研究态） | Out-of-Scope | — N/A | |
| 计划修改留痕 | SDD 文档链 | ✅ | Spec→Plan→Tasks→Implement→本报告 |
| 证据追溯 | AC→文件→测试 | ✅ | §3 |
| 冲突处理 | 意图冲突=取最高置信（B-3）；恢复冲突属 CHK Spec | ✅ / ⚠️ | B-3 源码有、测不全 |
| 并发限制 | 非本 Spec 新增；未改 resume_lock | — N/A（见 CHK） | |
| 循环上限 | 非本 Spec；短路径跳过 evaluate | ✅ 短路径→END |
| 过程留痕 | 文档 + `[intent-degraded]`/`[intent-config]` | ✅ | |
| 安全控制 | 拒答固定文案；不回显密钥；Jail/Filter 未改 | ✅ | |
| 报告生成条件 | Out-of-Scope | — N/A | |
| 状态转移 | intent 字段 + 路由节点；短/长路径分流 | ✅ | |

**未通过且需退阶段的项：** 无 Spec Fail。  
**条件通过项：** → **Implement** 或人工冒烟；**不改** Spec/Plan/Tasks。

---

## 5. 人工审查专项

| 审查点 | 结论 | 备注 |
|--------|------|------|
| 状态转移（intent→route→节点） | ✅ | 表驱动；短路径 END；长路径接既有链 |
| 并发边界 | — / ✅ | 本 Spec 未新增并发原语；CHK 锁仍在 |
| 循环上限 | ✅ | chitchat/clarify/refuse/web_disabled 不进 evaluate |
| 报告生成 | — | 非本 Spec |
| 安全控制 | ✅ | refuse/web_disabled 固定文案；降级日志无密钥 |
| 人审中断点保留 | ✅ | 双入口 `interrupt_before` |
| first_chatbot Prompt 削弱 | ✅ | 不再「必须且只能」调用 search_context |
| 观测 wrap | ✅ | intent + 四回复节点 wrap_node |

---

## 6. 合并记录

| 字段 | 内容 |
|------|------|
| 变更集主题 | P0：Intent 节点 + 显式意图路由表 |
| 主要路径 | `utils/settings.py`、`graph/my_state.py`、`graph/intent_route_table.py`、`graph/intent_node.py`、`graph/intent_reply_nodes.py`、`graph/all_router.py`、`graph/workflow.py`、`graph/workflow_gradio.py`、`docs/CONFIG.md`、`.env.example`、`tests/test_settings_intent.py`、`tests/test_intent_*.py` |
| 对应 Tasks | T01–T12 |
| 验证门禁 | pytest 152 ✅ · intent 45 ✅ · 双入口源码 ✅ · ruff/mypy SKIP · 前端 N/A · hygiene SKIP（文档已审） |
| 合并决议 | **建议合并（Conditional Pass）**；跟进：实 LLM 冒烟、B-3 列表单测、可选超时单测、CI 装 ruff/mypy |
| 回退指引 | 条件项不通过时回 **Implement**；无需改 Spec/Plan |

---

## 7. 未通过 / 条件通过 → 退阶矩阵

| 项 | 状态 | 退回阶段 | 待改文档/产物 |
|----|------|----------|----------------|
| 真实 LLM 意图冒烟 | ⚠️ | **Implement** / 人工 | CONFIG §1.4；**不改** Spec/Plan（D21） |
| AC-S1 双入口实机同输入 | ⚠️ | 人工 | CLI + Gradio 各一次 |
| B-1 空输入专用测 | ⚠️ | **Implement**（可选） | 可增单测 |
| B-3 多意图列表取 max 单测 | ⚠️ | **Implement**（可选） | `test_intent_node` |
| E-1 真实超时单测 | ⚠️ | **Implement**（可选） | Fake 阻塞+短 timeout |
| ruff / mypy | SKIP | 工程环境 | 安装后纳入 CI |
| 前端 Vitest/build/e2e | N/A | — | 无前端工程 |
| 多轮研究/资料去重/证据冲突 | N/A | — | 其它 Spec |
| Spec Fail | 无 | — | — |

---

## 8. 检查清单（用户要求项对照）

| 检查 | 结果 |
|------|------|
| 是否检查任务中断、恢复、证据不足、资料冲突、并发限制、循环上限和过程留痕 | **已检查**：§4/§5；中断恢复以不破坏 CHK + B-8 结构验收；证据不足→P1/P2；资料冲突/研究态 N/A；并发属 CHK；循环=短路径跳过 evaluate；过程留痕 ✅ |
| 未通过项是否明确标注退回阶段和待修改文档 | **是**：§7；本轮无 Fail，仅 ⚠️→Implement/人工 |
| 验收表是否为每条 AC 填写实现文件、测试名称、运行结果和人工审查结论 | **是**：§3 |
| 后端 pytest、ruff、mypy，前端 lint、Vitest、build 和 E2E 是否全部有结果记录 | **是**：§2（ruff/mypy=SKIP；前端四项=N/A） |

---

## 9. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 Validate + 合并记录；对照 Spec v1.1.0 全 AC |

---

**签署栏（人工）**

| 角色 | 姓名 | 日期 | 意见 |
|------|------|------|------|
| 实现方 | AI | 2026-12-14 | Conditional Pass，建议合入 |
| 审查方 | （待填） | | |
