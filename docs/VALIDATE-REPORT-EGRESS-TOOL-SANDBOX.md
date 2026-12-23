# 验证报告 — SPEC-EGRESS-TOOL-SANDBOX-001（Egress Proxy + 工具超时/配额）

| 项 | 内容 |
|----|------|
| Spec | `docs/spec-egress-tool-sandbox.md` **v1.1.0**（Clarified） |
| Plan | `docs/plan-egress-tool-sandbox.md` **v1.0.2**（Locked） |
| Tasks | `docs/tasks-egress-tool-sandbox.md` **v1.0.1**（T01–T08 Implement 完成） |
| 验证日期 | 2026-12-14 |
| 验证人 | AI Implement + 自动化执行（本报告含人工审查结论栏） |
| 范围声明 | **仅验收本 Spec**。清单中「多轮研究 / 资料去重 / 资料冲突 / 报告生成」等属其它能力线，见 §4 **N/A**。「任务中断/恢复」= 人审 `interrupt_before` **不削弱**（AC-P2）；「证据不足」≈ 空名单/策略拒绝/超时无成功内容；「并发限制」= 工具并发 K + 配额；「循环上限」≈ 有界重试/超时（经 sandbox→resilient）；「过程留痕」= `[egress-*]`/`[tool-*]` 日志前缀。 |

---

## 1. 结论摘要

| 判定 | 说明 |
|------|------|
| **规格符合性** | **有条件通过（Conditional Pass）** |
| 自动化核心门禁 | pytest 全量 **242 passed** · egress/sandbox 单测全绿 · 双入口/`my_search`→`run_tool` 源码门禁 ✅ |
| Spec 级 Fail | **无** |
| 条件通过项 | 实网智谱出站冒烟未跑（Plan D22：非合入硬门禁）；CLI/Gradio 实机对等注入未跑（同源 `my_search` 源码门禁替代） |
| 工具链缺口 | **ruff / mypy**：Validate 当日未取得稳定探测结果 → **SKIP**；**无前端工程**（lint/Vitest/build/e2e = **N/A**） |

**合入建议：** Conditional Pass 可合入；上线前配置 `EGRESS_ALLOWLIST`（须覆盖 `EGRESS_WEB_SEARCH_HOST`）并做一次联网工具冒烟（非门禁）。条件项 → **Implement**/运维；**不回** Clarify/Plan/Tasks。

---

## 2. 全量自动化与工具链结果

| 检查项 | 命令 / 范围 | 结果 | 备注 |
|--------|-------------|------|------|
| 后端 pytest（全量） | `python -m pytest tests/ -q` | **PASS** **242 passed** | 2026-12-14；1 warning（LangGraph） |
| 后端 pytest（本能力） | `test_settings_egress_tool` / `test_egress_*` / `test_tool_sandbox_*` | **PASS** | Implement 与 Validate 均绿 |
| 后端 ruff | — | **SKIP** | 环境探测未完成 |
| 后端 mypy | — | **SKIP** | 环境探测未完成 |
| 前端 lint | — | **N/A** | 无独立前端包 / 无 `package.json` |
| 前端 Vitest | — | **N/A** | 同上 |
| 前端 build | — | **N/A** | 同上 |
| 端到端 E2E | — | **N/A / 未跑** | 无 Playwright；实网智谱非硬门禁（D22） |

静态探针（源码审查）：

- `my_search` → `run_tool`；空 allowlist deny-all；`interrupt_before` 双入口仍在；`path_jail` 未改语义  
- CONFIG §1.7 + `.env.example` 含 `EGRESS_*` / `TOOL_*`  
- Plan 修订链：v1.0.0→v1.0.2（D25/D26 等）可追溯  

---

## 3. Spec 验收表（逐条 AC）

图例：✅ 通过 · ⚠️ 条件通过 · ❌ 未通过 · — 不适用

### 3.1 出站策略

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-E1** 名单外出站拒绝 | `utils/egress_policy.py`；`utils/tool_sandbox.py`；`graph/tools.py` | `test_assert_deny`；`test_run_tool_egress_deny`；`test_empty_allowlist_denies` | ✅ | ✅ |
| **AC-E2** 名单内可出站 | `assert_egress_allowed`；D25 host∈名单 | `test_assert_allow`；`test_allowlist_and_host_match_ok` | ✅ | ✅；⚠️ 实网智谱非门禁 |
| **AC-E3** 策略故障 fail-closed | `assert_egress_allowed` 捕获内部异常 | `test_fail_closed` | ✅ | ✅ |

### 3.2 超时 / 配额 / 输出 / 并发

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-T1** 工具超时结束 | `run_tool` + `min(TOOL,DEP_WEB)` + `resilient_call` | `test_run_tool_timeout` | ✅ | ✅ |
| **AC-Q1** 单用户超配额 | 滑动窗口；固定文案 | `test_quota_r_plus_one`；`test_run_tool_quota` | ✅ | ✅ |
| **AC-Q2** 用户隔离 | 每 user 字典窗口 | `test_quota_users_isolated` | ✅ | ✅ |
| **AC-O1** 输出截断 | `truncate_output` + `…[tool-output-truncated]` | `test_truncate_*`；`test_run_tool_truncate` | ✅ | ✅ |
| **AC-K1** 工具并发触限 | `BoundedSemaphore` 非阻塞 | `test_concurrency_k_plus_one`；`test_run_tool_concurrency` | ✅ | ✅ |

### 3.3 配置与一致性 / 并存

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-C1** 参数可外置 | `settings.py`；`docs/CONFIG.md`；`.env.example` | settings 单测；文档 rg（Implement） | ✅ | ✅ |
| **AC-C2** 非法配置安全 | 数值回退 + 空名单 deny-all | `test_egress_tool_illegal_fallback`；`test_empty_deny_all` | ✅ | ✅ |
| **AC-S1** 双入口一致 | 共用 `graph.tools.my_search` | `test_workflows_share_my_search`；`test_egress_dual_entry_gates` | ✅ | ✅；⚠️ 无实机双入口注入 |
| **AC-P1** 不削弱 Jail | 未改 `path_jail` 语义 | `test_interrupt_and_jail_still_present` | ✅ | ✅ |
| **AC-P2** 保留人审中断 | `interrupt_before` 仍在 | 同上 + 源码审查 | ✅ | ✅ |
| **AC-P3** 无密钥泄露 | 固定文案常量 | `test_fixed_messages_no_secrets`；truncate 测 | ✅ | ✅ |

---

## 4. 通用检查项映射（清单重点）

| 检查主题 | 本 Spec 映射 | 结论 | 回退阶段 |
|----------|--------------|------|----------|
| 任务中断 / 恢复 | AC-P2：不删 `interrupt_before`；恢复仍走既有 CHK | ✅ | — |
| 证据不足 | 拒绝/超时/配额返回固定失败文案，不假装检索成功 | ✅ | — |
| 资料冲突 / 去重 / 多轮研究 / 报告生成 | **Out of Scope**（其它 Spec） | — N/A | — |
| 并发限制 | AC-K1 工具并发；AC-Q* 配额 | ✅ | — |
| 循环上限 | sandbox→`resilient_call` 有界重试 + 超时 | ✅ | — |
| 过程留痕 | `[egress-deny]` / `[tool-quota|concurrency|timeout|output-limit]` | ✅ 源码+单测日志路径 | — |
| 计划修改可追溯 | Plan v1.0.0→v1.0.2（D25/D26）；Tasks v1.0.1 | ✅ | — |
| 状态转移 | 联网关→不进 sandbox；deny/quota/并发/超时分支文案 | ✅ 人工审查 | — |
| 安全控制 | allowlist deny-all；固定文案；Jail/人审并存 | ✅ | — |

**未通过项：** 无 Spec 级 Fail。条件项（实网冒烟、实机双入口）**不**触发回 Clarify/Plan/Tasks。

---

## 5. 人工审查摘要

| 主题 | 结论 |
|------|------|
| 状态转移 | `enable_web_search=false` 提前返回；否则 `run_tool` 顺序 egress→配额→并发→调用→截断 |
| 并发边界 | K=4 默认；非阻塞拒绝；与入口 Rate 限流分层 |
| 循环/超时上限 | `min(TOOL_TIMEOUT_MS, DEP_TIMEOUT_WEB_MS)`；禁止无限等 |
| 报告生成条件 | N/A（本 Spec 无报告产物） |
| 安全控制 | 空名单 deny-all；fail-closed；不泄密钥；不削弱 Jail |

---

## 6. 合并记录

| 项 | 内容 |
|----|------|
| 建议合入 | **是**（Conditional Pass） |
| 合入范围 | `utils/egress_policy.py`、`utils/tool_sandbox.py`、`utils/settings.py`、`graph/tools.py`、CONFIG/`.env.example`、相关 tests；Rate 门禁测适配 `run_tool` |
| 合入前必读 | 生产须配置 `EGRESS_ALLOWLIST`（含搜索 host），否则联网工具一律拒绝出站 |
| 后续非门禁 | 实网智谱 + 双入口过载注入冒烟 |
| 回退文档 | 无强制；条件项无需改 Spec/Plan/Tasks |

---

## 7. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 Validate：Conditional Pass；242 pytest passed |

---

**SDD 状态：** SPEC-EGRESS-TOOL-SANDBOX-001 **Validate 完成（Conditional Pass）**。
