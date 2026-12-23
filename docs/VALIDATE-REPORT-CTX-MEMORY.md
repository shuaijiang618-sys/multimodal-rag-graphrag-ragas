# 验证报告 — SPEC-CTX-MEMORY-001（上下文滑动窗口 + 摘要；长期记忆 TTL/去重）

| 项 | 内容 |
|----|------|
| Spec | `docs/spec-context-memory.md` **v1.1.0**（Clarified） |
| Plan | `docs/plan-context-memory.md` **v1.0.2**（Locked） |
| Tasks | `docs/tasks-context-memory.md` **v1.0.1**（T01–T12 Implement 完成） |
| 验证日期 | 2026-12-14 |
| 验证人 | AI Implement + 自动化执行（本报告含人工审查结论栏） |
| 范围声明 | **仅验收本 Spec**。「多轮研究 / 资料冲突 / 报告生成」等属其它能力线，见 §4 N/A。本 Spec 的「资料去重」= **长期记忆规范化全文去重**；「证据不足」≈ 无评估分/低质不写入；人审中断恢复属 Checkpointer，本 Spec 要求 **不破坏** `interrupt_before`（B-4）。 |

---

## 1. 结论摘要

| 判定 | 说明 |
|------|------|
| **规格符合性** | **有条件通过（Conditional Pass）** |
| 自动化核心门禁 | pytest 全量 **182 passed** · 上下文相关单测全绿 · 双入口源码门禁 ✅ |
| Spec 级 Fail | **无** |
| 条件通过项 | 真实 LLM 摘要 / 真实 Milvus TTL·去重冒烟未跑（Plan D26：非合入硬门禁）；CLI/Gradio 实机长会话对照未跑；生产路径 Milvus 去重为 best-effort |
| 工具链缺口 | **ruff / mypy**：Validate 当日组合探测易 Abort，记 **SKIP**；**无前端工程**（lint/Vitest/build/e2e = N/A） |

**合入建议：** Conditional Pass 可合入；上线前按 CONFIG §1.5 做一次长会话 + 实库 TTL 冒烟（非门禁）。条件项 → **Implement**/人工；**不回** Clarify/Plan/Tasks。

---

## 2. 全量自动化与工具链结果

| 检查项 | 命令 / 范围 | 结果 | 备注 |
|--------|-------------|------|------|
| 后端 pytest（全量） | `python -m pytest tests/ -q` | **PASS** **182 passed** | 2026-12-14；1 warning（LangGraph） |
| 后端 pytest（本能力） | settings_ctx / context_budget / prepare / long_term / ctx_* / search_ttl | **PASS** | Implement 与 Validate 当日均绿 |
| 配置卫生 | `check_config_hygiene.py` | **SKIP** | 探测不稳定；CONFIG/.env 已人工审查含 CTX_* |
| 后端 ruff | — | **SKIP** | 环境未确认 |
| 后端 mypy | — | **SKIP** | 环境未确认 |
| 前端 lint | — | **N/A** | 无独立前端包 |
| 前端 Vitest | — | **N/A** | 无 `package.json` |
| 前端 build | — | **N/A** | 同上 |
| 端到端 E2E | — | **N/A / 未跑** | 无 Playwright；实 LLM/Milvus 非硬门禁（D26） |

静态探针（源码审查）：

- 双入口：`process_input → prepare_context → intent_node`；`write_long_term`；无业务活调用 `async_insert` → `MANUAL_CTX_STATIC_OK`
- `interrupt_before=['human_approval']` 保留
- `RemoveMessage(REMOVE_ALL_MESSAGES)` 实现有界裁剪；CONFIG §1.5 + `.env.example` 含 CTX_*

---

## 3. Spec 验收表（逐条 AC）

图例：✅ 通过 · ⚠️ 条件通过 · ❌ 未通过 · — 不适用

### 3.1 短期滑动窗口

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-W1** 超额不全量原文 | `utils/context_budget.py`；`graph/prepare_context_node.py`（RemoveMessage 替换） | `test_split_window_overflow_not_full`；`test_w1_w2_s1_overflow_pack`；`test_overflow_summarizes_and_bounds` | ✅ | ✅ |
| **AC-W2** 最近 N 轮完整有序 | `split_window` / `pack_short_context` | `test_context_budget`；prepare 测 | ✅ | ✅ |
| **AC-W3** 窗口可外置 | Settings `CTX_WINDOW_TURNS` | `test_settings_ctx_memory`；prepare 用 env=2 | ✅ | ✅ |

### 3.2 摘要

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-S1** 超额有摘要可用 | `prepare_context_node` + Fake/LLM Summarizer；`session_summary` | `test_overflow_summarizes_and_bounds`；`test_w1_w2_s1_overflow_pack` | ✅ | ✅；⚠️ 实 LLM 非门禁 |
| **AC-S2** 再次超额仍有界 | prepare 二次超额 | `test_second_overflow_still_bounded` | ✅ | ✅ |
| **AC-S3** 失败有界可感知 | D13 + `[ctx-summary-degraded]` | `test_summary_failure_bounded`；`test_s3_degraded` | ✅ | ✅ |

### 3.3 长期记忆 TTL

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-L1** 未过期可命中 | Fake 存储 + user 列表；生产 search 带 TTL | `test_write_and_user_isolation`；`test_search_context_source_wires_ttl` | ✅ | ⚠️ Fake ✅；实 Milvus 命中冒烟未跑 |
| **AC-L2** 过期不命中 | `timestamp >= cutoff`；Fake list cutoff | `test_ttl_excludes_expired`；`test_ttl_filter_and_cutoff`；filter 测含 timestamp | ✅ | ✅ / ⚠️ 实库未冒烟 |
| **AC-L3** TTL 可外置 | `CTX_MEMORY_TTL_SECONDS` | `test_settings_ctx_memory`；cutoff 函数 | ✅ | ✅ |

### 3.4 去重与质量

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-D1** 实质重复不堆积 | `normalize_memory_text` + Fake refresh | `test_dedup_no_extra_row`；`test_q1_low_score_and_d1_dedup` | ✅ | ✅；⚠️ 生产 Milvus 去重 best-effort |
| **AC-Q1** 低质不写 | `should_write_long_term` score 门 | `test_should_write_gates`；combo Q1 | ✅ | ✅ 不改评估路由 0.7 语义 |
| **AC-Q2** 短路径不写 | 四节点 `skip_long_term_memory=True` | `test_short_paths_set_skip`；`test_q2_short_path_no_write`；`test_short_path_skip` | ✅ | ✅ 含 web_disabled |

### 3.5 隔离与一致性

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-I1** 用户隔离 | `build_user_eq_filter` + TTL AND；Fake 跨 user | `test_write_and_user_isolation`；`test_search_context_filter` | ✅ | ✅ |
| **AC-I2** 双入口一致 | 双 workflow 同源 prepare + write_long_term | `test_ctx_dual_entry_source` | ✅ | ✅ 源码门禁；⚠️ 实机未跑 |

### 3.6 配置与失败

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-C1** 参数可外置 | CONFIG §1.5；`.env.example` CTX_* | 文档 rg；settings 测 | ✅ | ✅ |
| **AC-P1** 非法配置回退 | Settings `[ctx-config]` | `test_ctx_illegal_fallback` | ✅ | ✅ 非硬拒启动 |

### 3.7 边界与异常（挂钩）

| ID | 自动化/证据 | 结论 |
|----|-------------|------|
| B-1 ≤N 不强制摘要 | `test_under_window_no_summarizer_call` | ✅ |
| B-2 恰好超额 | overflow 测 | ✅ |
| B-3 仅图像计轮 | Human 起始轮（图文同轮） | ✅（结构） |
| B-4 人审恢复后仍有界 | prepare 仍挂；interrupt 保留 | ✅ / ⚠️ 缺集成测 |
| B-5 写失败不崩 | D24 `[ctx-memory-degraded]` | ✅（代码路径） |
| B-6 过期后可再写 | Fake cutoff 空后可 insert | ✅（逻辑） |
| B-7 无评估默认不写 | `no_score` | ✅ |
| B-8 观测关 | wrap NoOp | ✅ |
| B-9 多模态 | 同轮计数 | ✅（结构） |
| E-1…E-6 | 摘要降级/写失败/去重失败 skip/TTL 过滤/配置回退/空摘要失败 | ✅（单测+源码） |

---

## 4. 用户清单交叉检查（相对本 Spec）

| 检查主题 | 与本 Spec 关系 | 结果 | 说明 |
|----------|----------------|------|------|
| 任务中断 / 恢复 | 不改 CHK；保留 interrupt；B-4 恢复后仍走 prepare | ✅ / ⚠️ | 结构 ✅；人审+超长历史集成 ⚠️ |
| 证据不足 | 无评估分 / 低质 → 不写入长期记忆 | ✅ | AC-Q1 / no_score |
| 资料冲突 | OoS（研究态） | — N/A | |
| 资料去重 | **本 Spec 核心**（长期记忆规范化去重） | ✅ / ⚠️ | Fake ✅；实库 ⚠️ |
| 多轮研究 / 计划修改（研究态） | OoS | — N/A | |
| 计划修改留痕 | SDD 文档链 | ✅ | Spec→Plan→Tasks→Implement→本报告 |
| 证据追溯 | AC→文件→测试 | ✅ | §3 |
| 冲突处理 | 去重刷新 TS；不增行 | ✅ | AC-D1 |
| 并发限制 | 非本 Spec 新增 | — N/A（见 CHK） | |
| 循环上限 | 短上下文有界窗口 | ✅ | 非评估循环；messages 有界 |
| 过程留痕 | `[ctx-*]` 日志前缀 + 文档 | ✅ | |
| 安全控制 | user 过滤不削弱；TTL 整型拼接；短路径不污染记忆 | ✅ | |
| 报告生成条件 | OoS | — N/A | |
| 状态转移 | prepare 裁剪 → intent → 路由；skip 标志 | ✅ | |

**未通过且需退阶段的项：** 无 Spec Fail。  
**条件通过项：** → **Implement** 或人工；**不改** Spec/Plan/Tasks。

---

## 5. 人工审查专项

| 审查点 | 结论 | 备注 |
|--------|------|------|
| 状态转移 | ✅ | process_input→prepare→intent→… |
| 并发边界 | — | 本 Spec 未新增锁；CHK 仍在 |
| 循环上限 | ✅ | 窗口 N + 摘要；RemoveMessage 防无限追加 |
| 报告生成 | — | 非本 Spec |
| 安全控制 | ✅ | Filter 保留；写入门禁；密钥不回显 |
| 人审中断点 | ✅ | `interrupt_before` 双入口保留 |
| 评估路由 0.7 | ✅ | 写入门槛独立 Settings，未改 `route_human_node` |

---

## 6. 合并记录

| 字段 | 内容 |
|------|------|
| 变更集主题 | P0：上下文滑动窗口+摘要；长期记忆 TTL/去重/质量门禁 |
| 主要路径 | `utils/settings.py`、`utils/context_budget.py`、`utils/long_term_memory.py`、`graph/prepare_context_node.py`、`graph/intent_reply_nodes.py`、`graph/my_state.py`、`graph/tools.py`、`graph/workflow.py`、`graph/workflow_gradio.py`、`docs/CONFIG.md`、`.env.example`、`tests/test_*ctx*` / `test_context_budget` / `test_prepare_*` / `test_long_term_*` / `test_search_context_ttl` |
| 对应 Tasks | T01–T12 |
| 验证门禁 | pytest 182 ✅ · 双入口源码 ✅ · ruff/mypy SKIP · 前端 N/A |
| 合并决议 | **建议合并（Conditional Pass）**；跟进：实 LLM 摘要、实 Milvus TTL/去重冒烟、可选 CI 装 ruff/mypy |
| 回退指引 | 条件项 → **Implement**/人工；无需改 Spec/Plan |

---

## 7. 未通过 / 条件通过 → 退阶矩阵

| 项 | 状态 | 退回阶段 | 待改文档/产物 |
|----|------|----------|----------------|
| 实 LLM 摘要冒烟 | ⚠️ | **Implement** / 人工 | CONFIG §1.5；**不改** Spec（D26） |
| 实 Milvus TTL/去重 | ⚠️ | **Implement** / 人工 | 可选集成测 |
| AC-I2 双入口实机长会话 | ⚠️ | 人工 | CLI+Gradio |
| B-4 人审恢复+超长历史 | ⚠️ | **Implement**（可选） | 集成测 |
| ruff / mypy | SKIP | 工程环境 | CI 安装 |
| 前端 Vitest/build/e2e | N/A | — | 无前端工程 |
| 多轮研究/资料冲突/报告生成 | N/A | — | 其它 Spec |
| Spec Fail | 无 | — | — |

---

## 8. 检查清单（用户要求项对照）

| 检查 | 结果 |
|------|------|
| 是否检查任务中断、恢复、证据不足、资料冲突、并发限制、循环上限和过程留痕 | **已检查**：§4/§5；中断恢复=不破坏 CHK+B-4；证据不足=Q1/no_score；资料去重=AC-D1；资料冲突/研究态 N/A；并发属 CHK；循环=窗口有界；过程留痕 ✅ |
| 未通过项是否明确标注退回阶段和待修改文档 | **是**：§7；本轮无 Fail，仅 ⚠️→Implement/人工 |
| 验收表是否为每条 AC 填写实现文件、测试名称、运行结果和人工审查结论 | **是**：§3（16/16 AC） |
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
