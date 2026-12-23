# 验证报告 — SPEC-CHK-PERSIST-001（持久化 Checkpointer / 会话与人审可恢复）

| 项 | 内容 |
|----|------|
| Spec | `docs/spec-checkpointer.md` **v1.1.0**（Clarified） |
| Plan | `docs/plan-checkpointer.md` **v1.1.0**（Locked） |
| Tasks | `docs/tasks-checkpointer.md` **v1.0.1**（T01–T11） |
| 验证日期 | 2026-12-13 |
| 验证人 | AI Implement + 自动化执行（本报告含人工审查结论栏） |
| 范围声明 | **仅验收本 Spec**；「多轮研究 / 资料去重 / 证据冲突」等属其它能力线，见 §4 N/A。本 Spec **核心即**任务中断（人审）与恢复。 |

---

## 1. 结论摘要

| 判定 | 说明 |
|------|------|
| **规格符合性** | **有条件通过（Conditional Pass）** |
| 自动化核心门禁 | hygiene ✅ · pytest **107 passed** · checkpointer 相关 **26** 全绿 · mypy(checkpointer_factory/settings) ✅ |
| Spec 级 Fail | **无** |
| 条件通过项 | 真实 Postgres / 实机双进程人审恢复未跑（Plan D18：非合入硬门禁）；postgres 路径 `pg_advisory_lock` 以源码+内存锁测覆盖，缺实库锁集成测 |
| 工具链缺口 | **ruff 未安装**（SKIP）；**无前端工程**（lint/Vitest/build/e2e = N/A） |

**合入建议：** 可按 Conditional Pass 合入；上线前按 CONFIG §1.3 勾选真实 Postgres 人审恢复冒烟。条件项回 **Implement**（补测/人工），**不回** Clarify/Plan/Tasks。

---

## 2. 全量自动化与工具链结果

| 检查项 | 命令 / 范围 | 结果 | 备注 |
|--------|-------------|------|------|
| 配置卫生 | `python scripts/check_config_hygiene.py` | **PASS** | CONFIG HYGIENE OK |
| 后端 pytest（全量） | `python -m pytest tests/ -q` | **PASS** **107 passed** | 1 warning（LangGraph） |
| 后端 pytest（本能力） | `-k checkpointer` | **PASS** **26 passed** | settings+factory+AC |
| 后端 ruff | `ruff check …` | **SKIP** | 环境未安装 ruff |
| 后端 mypy | `mypy utils/checkpointer_factory.py utils/settings.py --ignore-missing-imports` | **PASS** | Success: no issues in 2 files |
| 前端 lint | — | **N/A** | 无独立前端包 |
| 前端 Vitest | — | **N/A** | 无 `package.json` |
| 前端 build | — | **N/A** | 同上 |
| 端到端 E2E | — | **N/A / 未跑** | 无 Playwright；实库冒烟见 §7 |
| 依赖 | `requirements.txt` | **PASS** | `langgraph-checkpoint-postgres`；无 Redis checkpointer 包 |

静态探针（Validate 当日）：双入口 `get_checkpointer`、无手写 `InMemorySaver(`、`resume_lock`/`assert_not_expired`、`interrupt_before=['human_approval']`、Fatal/TTL/advisory/Fake、CONFIG 警告与 `.env.example` → `MANUAL_CHK_STATIC_OK`。

---

## 3. Spec 验收表（逐条 AC）

图例：✅ 通过 · ⚠️ 条件通过 · ❌ 未通过 · — 不适用

### 3.1 会话持久化

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-C1** 持久化写入进程外/可共享存储 | `utils/checkpointer_factory.py` `DurableFakeSaver` / `PostgresSaver`；双 workflow `get_checkpointer()` | `test_c1_state_survives_new_graph_instance`；`test_durable_fake_shared_across_instances` | ✅ | ⚠️ **条件通过**：Fake 证明跨 Graph 实例存活（Spec 允许测试替身）；**真实 Postgres 未冒烟**（D18）。 |
| **AC-C2** 同会话可接续 | Fake + `thread_id`；入口 `ensure_session_id` | `test_c2_same_thread_continues` | ✅ | ✅ |
| **AC-C3** 跨会话隔离 | 不同 `thread_id` | `test_c3_threads_isolated` | ✅ | ✅ |
| **AC-C4** TTL 过期不可恢复 | `assert_not_expired` / `checkpoint_touch`；文案「会话已失效」 | `test_c4_expired_session`；`test_touch_expired` | ✅ | ✅ |

### 3.2 人审可恢复

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-H1** 跨进程（等价：新 Graph 实例）恢复 | Fake + `interrupt_before`；`update_state` 后续 | `test_h1_h2_resume_across_new_graph_instances` | ✅ | ⚠️ 等价于丢弃内存图、同 saver 恢复；**未做真实进程重启+Postgres** |
| **AC-H2** 跨实例恢复 | 同 H1 双 compile 共享 Fake；生产=共享 URI | 同上 | ✅ | ⚠️ 同构验收；实多机非门禁 |
| **AC-H3** memory 不要求跨重启 + 文档标明 | 默认 `InMemorySaver`；CONFIG 警告 | `test_default_memory`；CONFIG 审查 | ✅ | ✅ 文档含「不可跨重启/跨实例」 |
| **AC-H4** 并发恢复不串话 | `resume_lock`；冲突文案 | `test_h4_resume_lock_conflict`；`test_resume_lock_conflict` | ✅ | ⚠️ 内存锁路径已测；postgres `pg_try_advisory_lock` **源码有、缺实库/mock 调用断言** |

### 3.3 默认、配置与双入口

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-S1** 生产推荐非未警告内存 | `docs/CONFIG.md` §1.3 | 文档审查 | ✅ | ✅ 生产必须 postgres + memory 醒目警告 |
| **AC-S2** 配置外置 | Settings `CHECKPOINT_*`；`.env.example` 占位 | `test_settings_checkpointer`；`.env.example` | ✅ | ✅ 无真实口令入库 |
| **AC-S3** CLI 与 Gradio 均可恢复 | 双文件工厂+闸门 | `test_dual_entry_uses_factory_not_handwritten_memory` | ✅ | ✅ 源码门禁；⚠️ 两端实机 E2E 未跑 |

### 3.4 安全与失败

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-P1** 日志/错误无口令 | `_redact_uri` + `safe_error_message` | `test_p1_no_password_in_logs`；`test_postgres_invalid_uri_fatal_not_memory` | ✅ | ✅ |
| **AC-P2** persist 硬失败不降级 | `CheckpointerFatalError`；不返回 InMemory | `test_p2_postgres_bad_uri_fatal`；`test_postgres_missing_uri_fatal` | ✅ | ✅ |

### 3.5 边界与异常（挂钩）

| ID | 自动化/证据 | 结论 |
|----|-------------|------|
| B-1 缺 thread_id | `test_ensure_session_id_*` | ✅ 生成 UUID |
| B-2 TTL | AC-C4 | ✅ |
| B-3 并发 | AC-H4 | ✅ / ⚠️ 见上 |
| B-4 仅图像 | 未改 only_image 路由；同 checkpointer | ✅（源码） |
| B-5 Langfuse | 观测独立；未改 tracing 语义 | ✅ |
| B-6 不迁移 | CONFIG 声明 | ✅ |
| E-1/E-2 | Fatal + timeout 配置 | ✅ |
| E-3 无状态 | `test_e3_missing_thread_no_blank_success` | ✅ |
| E-4 写失败不宣称可恢复 | 入口 catch Fatal/Expired/Conflict；approve 仅成功 `next` 后 | ✅（源码） |
| E-5 非法 backend | `test_illegal_backend_hard_fail` | ✅ |

---

## 4. 用户清单交叉检查（相对本 Spec）

| 检查主题 | 与本 Spec 关系 | 结果 | 说明 |
|----------|----------------|------|------|
| 任务中断 / 恢复 | **本 Spec 核心**（人审 interrupt + 持久化恢复） | ✅ / ⚠️ | Fake 双实例恢复 ✅；实库实进程 ⚠️ |
| 证据不足 | 无「研究证据」概念 | — N/A | 对应：缺 URI/后端失败 → Fatal 可区分 |
| 资料冲突 / 去重 | Out-of-Scope | — N/A | |
| 多轮研究 / 计划修改（研究态） | Out-of-Scope | — N/A | |
| 计划修改留痕 | 过程文档 | ✅ | Spec→Plan→Tasks→Implement→本报告 |
| 证据追溯 | AC→文件→测试 | ✅ | §3 |
| 冲突处理 | 恢复冲突 AC-H4；文档冲突无 | ✅ | ResumeConflictError |
| 并发限制 | AC-H4 同会话互斥 | ✅ / ⚠️ | 见 H4 |
| 循环上限 | Out-of-Scope | — N/A | 未改评估循环 |
| 过程留痕 | 文档链 | ✅ | |
| 安全控制 | AC-P1/P2、口令脱敏 | ✅ | |
| 报告生成条件 | Out-of-Scope | — N/A | |
| 状态转移 | 人审 interrupt → 恢复 | ✅ | 未改 approve/rejected 语义；Store 仍内存（D8） |

**未通过且需退阶段的项：** 无 Spec Fail。  
**条件通过项：** → **Implement** 或人工冒烟；**不改** Spec/Plan/Tasks。

---

## 5. 人工审查专项

| 审查点 | 结论 | 备注 |
|--------|------|------|
| 人审中断点保留 | ✅ | 双入口 `interrupt_before=['human_approval']` |
| 恢复闸门顺序 | ✅ | TTL → lock → update_state/astream → touch |
| 硬失败不降级 | ✅ | postgres 失败非 InMemorySaver |
| 默认 memory vs 生产 postgres | ✅ | 文档强制；非矛盾 |
| Store 未持久化 | ✅ | 符合 Plan D8 / OoS |
| 状态转移 | ✅ | 人审路径语义未改 |
| 并发边界 | ✅ / ⚠️ | 进程内锁已测；PG advisory 源码在 |
| 循环上限 | — | 非本 Spec |
| 报告生成 | — | 非本 Spec |
| 安全：口令/URI | ✅ | |

---

## 6. 合并记录

| 字段 | 内容 |
|------|------|
| 变更集主题 | P0：Postgres Checkpointer（会话与人审可恢复） |
| 主要路径 | `utils/checkpointer_factory.py`、`utils/settings.py`、`graph/workflow.py`、`graph/workflow_gradio.py`、`docs/CONFIG.md`、`.env.example`、`代码/requirements.txt`、`tests/test_*checkpointer*` |
| 对应 Tasks | T01–T11 |
| 验证门禁 | hygiene ✅ · pytest 107 ✅ · checkpointer 26 ✅ · mypy ✅ · ruff SKIP · 前端 N/A |
| 合并决议 | **建议合并（Conditional Pass）**；跟进：真实 Postgres 人审恢复冒烟、可选 advisory mock 测、CI 装 ruff |
| 回退指引 | 条件项不通过时回 **Implement**；无需改 Spec/Plan |

---

## 7. 未通过 / 条件通过 → 退阶矩阵

| 项 | 状态 | 退回阶段 | 待改文档/产物 |
|----|------|----------|----------------|
| AC-C1/H1/H2 真实 Postgres + 进程重启 | ⚠️ | **Implement** / 人工 | CONFIG 冒烟清单；**不改** Spec/Plan |
| AC-H4 postgres advisory 集成断言 | ⚠️ | **Implement**（可选） | 可增 mock 测 |
| AC-S3 双入口实机 E2E | ⚠️ | 人工 | Gradio/CLI 各跑一次恢复 |
| ruff | SKIP | 工程环境 | 安装后纳入 CI |
| 前端 Vitest/build/e2e | N/A | — | 无前端工程 |
| 多轮研究/资料去重/证据冲突 | N/A | — | 其它 Spec |
| Spec Fail | 无 | — | — |

---

## 8. 检查清单（用户要求项对照）

| 检查 | 结果 |
|------|------|
| 是否检查任务中断、恢复、证据不足、资料冲突、并发限制、循环上限和过程留痕 | **已检查**：中断/恢复为本 Spec 核心（§3.2/§5）；证据不足/资料冲突/循环/报告对本 Spec 为 N/A（§4）；并发=H4；过程留痕 ✅ |
| 未通过项是否明确标注退回阶段和待修改文档 | **是**：§7；本轮无 Fail，仅 ⚠️→Implement/人工 |
| 验收表是否为每条 AC 填写实现文件、测试名称、运行结果和人工审查结论 | **是**：§3 |
| 后端 pytest、ruff、mypy，前端 lint、Vitest、build 和 E2E 是否全部有结果记录 | **是**：§2（ruff=SKIP；前端四项=N/A） |

---

## 9. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-13 | 首版 Validate + 合并记录；对照 Spec v1.1.0 全 AC |

---

**签署栏（人工）**

| 角色 | 姓名 | 日期 | 意见 |
|------|------|------|------|
| 实现方 | AI | 2026-12-13 | Conditional Pass，建议合入 |
| 审查方 | （待填） | | |
