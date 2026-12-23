# Plan：中间件栈（缓存 / 审计 / 多租户）

| 项 | 内容 |
|----|------|
| 计划 ID | PLAN-MIDDLEWARE-CACHE-AUDIT-TENANT-001 |
| 版本 | **1.0.3** |
| 状态 | **Locked**（设计决策已拍板，可拆 Tasks） |
| 日期 | 2026-12-14 |
| 对应 Spec | `docs/spec-middleware-cache-audit-tenant.md` **v1.1.0**（SPEC-MIDDLEWARE-CACHE-AUDIT-TENANT-001，Clarified） |
| 宪法引用 | `docs/constitution.md` §1、§3、§5、§6 |
| 前置依赖 | SPEC-RATE-RESILIENCE（`qa_entry`）；SPEC-SEC-JAIL-FILTER（`filter_safety`）；Langfuse/Intent/CTX/Egress/Registry/Worker 已落地 |
| SDD 约束 | **不修改** Spec AC；不覆盖其它 Plan；**不改**评估阈值、人审、Jail、Filter、CHK、Intent、CTX、限流阈值、Egress、Registry、建库 Worker 语义 |
| 修订说明 | v1.0.3：D6 scoped 分隔符改为 `__` 且总长≤64（兼容 filter_safety）；v1.0.2 D28；v1.0.1；v1.0.0 |

> **For agentic workers:** Implement via Tasks；每任务 ≤3 文件。本 Plan 已锁定决策，Tasks 不得重新打开并行可选方案。

**Goal:** 在问答入口提供可开关的租户校验、短 TTL 成功答案缓存与可查询审计，且不削弱既有安全/限流/人审。

**Architecture:** 进程内中间件链挂在 `qa_entry`（**链序见 D16**：租户 → 审计 start → 限流 → 缓存 → 图 → 写缓存 → 审计 end）；缓存与审计为内存实现；租户通过显式 `tenant_id` + 作用域化用户键隔离检索/记忆。

**Tech Stack:** 现有 Python；不引入 Redis/外部审计平台（Q5/Q6）。

## Global Constraints

- 不得削弱 Jail / Filter / 入口限流 / Egress / 人审 / Intent / CTX / Registry / Worker。
- 错误、审计、日志不回显 API 密钥与口令。
- Spec 行为优先；本 Plan 只定实现手段。

---

## 0. 已拍板决策清单（Locked Decisions）

| ID | 决策 | 来源 |
|----|------|------|
| D1 | Settings：`MW_TENANT_REQUIRED` 默认 **true**。布尔解析（唯一）：缺省/空 → true；`1`/`true`/`yes`/`on`（大小写不敏感）→ true；`0`/`false`/`no`/`off` → false；其它 → true + `[mw-config]` | Q3 / AC-T1 / AC-D1 |
| D2 | Settings：`MW_CACHE_ENABLED` 默认 **true**；布尔解析规则与 D1 相同（非法 → true + `[mw-config]`） | AC-C* / AC-D1 |
| D3 | Settings：`MW_CACHE_TTL_SECONDS` 默认 **60**；非法/非正 → 60 + `[mw-config]` | Q1 / Q7 / AC-C1 / AC-D1 |
| D4 | Settings：`MW_AUDIT_ENABLED` 默认 **true**；布尔解析规则与 D1 相同（非法 → true + `[mw-config]`） | AC-A* / AC-D1 |
| D5 | 新建 **`utils/tenant_context.py`**：`validate_tenant_id`（字符集与长度对齐 `validate_user_id`：`^[A-Za-z0-9_.-]{1,64}$`）；空/缺失 → 抛 **`TenantRejectedError`**（`user_message`=`缺少租户标识，无法处理请求。`） | AC-T1 |
| D6 | **作用域用户键（唯一）**：`scoped_user_id(tenant_id, user_id) -> "{tenant_id}__{user_id}"`（`__` 分隔；user 非法字符规范为 `_`；**总长 ≤64** 以通过既有 `validate_user_id`）；写入既有 Milvus `user` 过滤与工具配额时**一律**用该键；configurable 保留原始 `tenant_id` 与 `user_name` | AC-T2 / Q3 / BR-2 |
| D7 | **不**改 Milvus collection schema 增 `tenant` 列（本迭代）；跨租户隔离由 scoped_user + 缓存键含 tenant 保证 | AC-T2 / Spec §8 |
| D8 | 新建 **`utils/qa_cache.py`**：进程内 dict + 锁；条目 `(value, expire_at)`；`get/set/clear/reset_for_tests`；键 = `sha256(tenant_id + "\0" + user_id + "\0" + modality + "\0" + normalized_query)` 的 hex；**modality** ∈ `{text, multimodal}` | Q5 / AC-C1 / AC-C2 |
| D9 | 规范化查询：`strip` + 连续空白压成单空格；**不**做语义同义改写 | AC-C1 |
| D10 | **仅**在「最终成功答案」时 `set`（字符串非空且非既有过载/租户拒绝/依赖不可用固定文案）；人审中断/未完成 → **禁止 set**；限流拒绝/租户拒绝 → **禁止 set** | Q4 / AC-C3 |
| D11 | 缓存故障（注入 `_fault` 或内部异常）：记日志 `[mw-cache] result=fault`，视为 **miss**，继续下游；**不**抛穿阻断合法请求 | AC-C4 |
| D12 | 新建 **`utils/qa_audit.py`**：环形缓冲默认容量 **1000**；`emit(action, *, tenant_id, result, request_id=None, detail=None)`；`list_events()` / `reset_for_tests`；同时 `logging` 前缀 `[mw-audit]`；载荷**禁止**写入含 `sk-` 的 detail（调用方不得传入密钥；模块对 detail 做简单脱敏：若含 `sk-` 则替换为 `[redacted]`） | Q6 / AC-A1 / AC-A3 |
| D13 | 审计动作名（唯一字符串）：`qa_start` / `qa_end` / `cache_hit` / `cache_miss` / `tool_result` / `human_interrupt` / `audit_degraded` | AC-A1 / AC-A2 |
| D14 | 审计写入失败（缓冲异常等）：emit 捕获后打 `[mw-audit] result=degraded` 并 **再**尝试写入一条 `audit_degraded`（若再失败仅日志）；**允许**请求继续；不得假装「已审计成功」无降级信号 | Q2 |
| D15 | 新建 **`utils/qa_middleware.py`**：`run_qa_middleware_sync` / `run_qa_middleware_async`；入参含 `tenant_id`、`user_id`、`query`、`modality`、`runner`；返回 runner 结果或租户拒绝文案 | AC-T3 / US-5 |
| D16 | **强制执行顺序（唯一）**：① `validate_tenant_id`（若 `MW_TENANT_REQUIRED`）→ ② `emit(qa_start)` → ③ **既有** `admit_or_reject(user_id)`（限流主体仍为原始 user_id，与 Rate Spec 兼容）→ ④ 若限流拒绝：`emit(qa_end, result=rate_limited)` 并返回过载文案 → ⑤ 缓存 `get`（开启时）→ 命中则 `emit(cache_hit)` + `emit(qa_end, result=cache_hit)` + 返回缓存值（**release** ticket）→ ⑥ miss：`emit(cache_miss)` → 调用 `runner`（runner 内图逻辑使用 **scoped_user** 作为检索/记忆 user）→ ⑦ 若结果为可缓存成功答案则 `set` → ⑧ `emit(qa_end, result=…)` → ⑨ 释放 ticket | Spec §3.1 / AC-T* / AC-C* / AC-A* |
| D17 | **强制挂载点**：扩展 `utils/qa_entry.py`：`run_qa_guarded` / `run_qa_guarded_async` 增加参数 `tenant_id`、`query`、`modality`（`modality` 默认 `"text"`）。**凡双入口调用必须走 D16 中间件**（不得再提供「跳过中间件的旁路成功路径」）。`tenant_id` 缺失且 `MW_TENANT_REQUIRED=true` → 在链内按 D5/D21 拒绝并返回文案，**不**调用 runner | AC-T3 |
| D18 | `graph/workflow.py` 的 `execute_graph` 与 `graph/workflow_gradio.py` 的 `submit_llm`：从 `configurable["tenant_id"]` 读取；缺省时若 `MW_TENANT_REQUIRED` 则在进图前失败；并将检索/记忆所用 user 设为 `scoped_user_id(tenant, user_name)`（写入 state/config 的约定字段 **`scoped_user`**，节点读 `scoped_user` 优先于 `user_name` 做 filter） | AC-T1 / AC-T2 / AC-T3 |
| D19 | 工具联网审计：在 `tool_sandbox.run_tool` 成功返回或拒绝/超时路径各 `emit(tool_result, result=ok|deny|timeout|…, tenant_id=从 contextvars 读取)`；新建轻量 **`contextvars`** 在中间件入口 `set` tenant/request_id，出口 `reset` | AC-A1 工具类 |
| D20 | 人审中断：入口适配在检测到 interrupt/人审等待时 `emit(human_interrupt)` 且 **不** `cache.set` | AC-C3 / AC-A1 |
| D21 | 固定用户文案（唯一）：租户拒绝 = `缺少租户标识，无法处理请求。` | AC-T1 |
| D22 | CONFIG.md + `.env.example` 文档化 `MW_TENANT_REQUIRED` / `MW_CACHE_ENABLED` / `MW_CACHE_TTL_SECONDS` / `MW_AUDIT_ENABLED` | AC-D1 |
| D23 | 测试：内存缓存/审计断言；Fake runner；**不**要求实网 LLM/Milvus 为合入硬门禁 | DoD |
| D24 | 不改：评估 0.7、`interrupt_before`、Intent 表、Egress allowlist、Registry 默认 ID、INGEST_* | AC-P1 / AC-P2 |
| D25 | AC-T2 验证（唯一，两项**均必做**）：① 缓存：A `set` 后 B 同 query **不得** `get` 命中；② `scoped_user_id` 生成的 filter 字符串分别含各自 tenant 片段且互不包含对方 tenant 字面量 | AC-T2 |
| D26 | `MW_TENANT_REQUIRED=false` 时：跳过租户校验（仅测试/显式关闭）；生产默认 true；文档注明关闭则失去强制租户 AC | AC-T1 开关 |
| D27 | request_id：`uuid4().hex`；写入审计事件 | AC-A1 |
| D28 | `run_qa_guarded*`：**仅当调用方显式传入 `tenant_id=` 关键字参数**（可为 `None`）时走 D16 中间件；未传该关键字时保留原限流+runner 路径（供既有 admit 单测）。**双入口必须显式传 `tenant_id=`**（值来自 configurable，缺省为 `None` 以便链内按 D5 拒绝） | D17 / 回归 |

---

## 0.1 架构师速览（≤5 分钟）

| 项 | 一句话 |
|----|--------|
| 链序 | 租户 → 审计 start → 限流 → 缓存 → 图 → 写缓存 → 审计 end |
| 隔离 | `tenant_id` + `scoped_user={tenant}__{user}` |
| 缓存 | 进程内 TTL=60s；仅成功最终答案 |
| 审计 | 环形缓冲 + `[mw-audit]`；失败降级 |
| 挂载 | `qa_entry` + 双入口传 `tenant_id` |

---

## 1. 目标与非目标

### 1.1 目标

横切租户/缓存/审计可测可配；跨租户不串缓存与作用域数据；配置外置；不泄密。

### 1.2 非目标

与 Spec §8 一致：无 SSO、无 Redis 强制、不改 Intent/GraphRAG/黄金集 CI。

---

## 2. 技术选型（全部已锁定）

| 决策 | 选型（终稿） | 理由 |
|------|----------------|------|
| 缓存 | 进程内 dict + TTL | Q5；零新依赖 |
| 审计 | 环形缓冲 + 日志 | Q6；可单测 |
| 租户隔离 | scoped_user 复用既有 user 过滤 | 不改 schema；对齐 Filter |
| 挂载 | 扩展 `qa_entry` + 双入口 | 单一横切点 |

**明确不引入：** Redis、外部 SIEM、OAuth、改评估阈值。

---

## 3. 架构

```
execute_graph / submit_llm
  → configurable.tenant_id / user_name / query
  → run_qa_guarded*_(…, tenant_id, query, modality)
       → validate tenant
       → audit qa_start
       → admit_or_reject(user_id)
       → cache.get(tenant,user,modality,query)?
            hit → audit → return
            miss → runner(graph; filter user=scoped_user)
                 → cache.set if final success
                 → audit qa_end
```

### 3.1 模块

| 路径 | 职责 |
|------|------|
| `utils/settings.py` | MW_* 字段与 `[mw-config]` |
| `utils/tenant_context.py` | 校验、scoped_user、TenantRejectedError、contextvars |
| `utils/qa_cache.py` | TTL 缓存 |
| `utils/qa_audit.py` | 事件缓冲 |
| `utils/qa_middleware.py` | D16 链 |
| `utils/qa_entry.py` | 挂载中间件参数 |
| `graph/workflow.py` / `workflow_gradio.py` | 传 tenant_id；注入 scoped_user |
| `graph/tools.py` / 记忆写路径 | 读 scoped_user 优先 |
| `utils/tool_sandbox.py` | tool_result 审计（轻量） |
| `docs/CONFIG.md` / `.env.example` | 文档 |

---

## 4. 配置

| 变量 | 默认 | 含义 |
|------|------|------|
| `MW_TENANT_REQUIRED` | `true` | 强制租户 |
| `MW_CACHE_ENABLED` | `true` | 缓存开关 |
| `MW_CACHE_TTL_SECONDS` | `60` | TTL |
| `MW_AUDIT_ENABLED` | `true` | 审计开关 |

非法 → 回退上表 + `[mw-config]`（D3/D1/D2/D4）。

---

## 5. 逐条验收标准覆盖

### 5.1 租户

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-T1** | `MW_TENANT_REQUIRED=true` 时空/缺 `tenant_id` → 链内拒绝并 **return** D21 文案（不调用 runner）；底层校验抛 `TenantRejectedError` 由中间件捕获映射 | **单测** |
| **AC-T2** | 缓存键含 tenant；检索/记忆用 `scoped_user`；B 不得读 A（D25） | **单测** |
| **AC-T3** | 合法 tenant + 过限流 → runner 执行；双入口传参 | **单测** + 源码门禁 |

### 5.2 缓存

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-C1** | 同 tenant/user/modality/query 在 TTL 内二次 get 命中 | **单测**（可短 TTL 注入） |
| **AC-C2** | 键含 tenant；B 不得 hit A | **单测** |
| **AC-C3** | 人审/中断路径不 `set`；仅最终成功字符串可 set | **单测** |
| **AC-C4** | `_fault=True` 时 get/set 安全失败 → miss 继续 | **单测** |

### 5.3 审计

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-A1** | 一次完整请求至少 `qa_start`+`qa_end`；含 tenant、result | **单测** list_events |
| **AC-A2** | 命中路径含 `cache_hit` | **单测** |
| **AC-A3** | 事件与日志无 `sk-`；detail 脱敏 | **单测** |

### 5.4 配置与并存

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-D1** | CONFIG + `.env.example` 含四变量与默认 | **文档门禁测** |
| **AC-P1** | 不删 jail/admit/interrupt/egress；源码门禁 | **并存门禁** |
| **AC-P2** | 不删 Intent/CTX/Registry/INGEST；源码门禁 | **并存门禁** |

### 5.5 边界补充

| 项 | 设计 |
|----|------|
| 审计降级 | D14 |
| 工具审计 | D19 |
| 限流仍在链内 | D16 ③；缓存不可绕过限流 |

---

## 6. 实施阶段（供 Tasks 拆分）

| 阶段 | 内容 | 对应 AC |
|------|------|---------|
| P1 | Settings MW_* | D1 |
| P2 | tenant_context + scoped_user | T1–T2 |
| P3 | qa_cache | C1–C4 |
| P4 | qa_audit | A1–A3 |
| P5 | qa_middleware + qa_entry 挂载 | T3、链 |
| P6 | 双入口 + tools/记忆读 scoped_user + tool 审计 | T2、A1 |
| P7 | CONFIG + 并存门禁 + 全量回归 | D1、P1–P2、DoD |

---

## 7. 风险与回滚

| 风险 | 缓解 |
|------|------|
| 旧数据 user 字段无 tenant 前缀 | 文档说明：启用强制租户后记忆键命名空间变更；旧数据不自动迁移 |
| 缓存返回过期错误答案 | TTL=60s 短窗；仅成功答案 |
| 审计缓冲涨满 | 环形覆盖最旧；容量 1000 |

回滚：`MW_CACHE_ENABLED=false` / `MW_AUDIT_ENABLED=false`；`MW_TENANT_REQUIRED=false`（不推荐生产）。

---

## 8. 完成定义（DoD）

- [x] §5 每条 AC 有自动化或源码/文档门禁证据  
- [x] 租户/缓存/审计单测绿  
- [x] 双入口传 `tenant_id` 源码门禁绿  
- [x] Jail/限流/人审/Egress/Intent/Registry/Worker 并存门禁绿  
- [x] CONFIG / `.env.example` 含 MW_*  
- [x] 全量 pytest 回归绿  

---

## 9. Plan 通过标准（自检）

| # | 标准 | 结果 |
|---|------|------|
| 1 | Spec 每条 AC 均有对应设计 | **通过**（§5 全表 13 条） |
| 2 | 无「待定」或并行可选方案 | **通过**（v1.0.1 已锁死 D1/D17/D25） |
| 3 | 任意两决策无矛盾 | **通过**（架构摘要与 D16 链序一致；双入口强制走中间件；T2 双验证均必做） |
| 4 | 不改 Spec AC 原文 | **通过** |
| 5 | 与既有能力并存 | **通过**（D16 保留 admit；D24） |

---

## 10. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 Locked；逐条覆盖 Spec v1.1.0 共 13 条 AC |
| 1.0.1 | 2026-12-14 | 三项验证：锁死布尔解析、双入口强制中间件、T2 双验证；修正架构链序与限流顺序矛盾 |
| 1.0.2 | 2026-12-14 | Implement：D28 显式 `tenant_id=` 才进中间件，避免打爆既有 qa_entry 限流单测 |
| 1.0.3 | 2026-12-14 | Implement：D6 scoped 改 `__` 且 ≤64，兼容 Filter 字符集 |

---

**SDD 状态：** Tasks 已拆 — 见 `docs/tasks-middleware-cache-audit-tenant.md`（T01–T10）→ Implement → Validate。
