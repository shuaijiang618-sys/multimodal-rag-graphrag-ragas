# Plan：持久化 Checkpointer（会话与人审可恢复）

| 项 | 内容 |
|----|------|
| 计划 ID | PLAN-CHK-PERSIST-001 |
| 版本 | **1.1.0** |
| 状态 | **Locked**（设计决策已拍板，可拆 Tasks） |
| 日期 | 2026-12-13 |
| 对应 Spec | `docs/spec-checkpointer.md` **v1.1.0**（SPEC-CHK-PERSIST-001，Clarified） |
| 宪法引用 | `docs/constitution.md` §2.6、§3.5、§4.3 |
| 前置依赖 | SPEC-CFG-EXT-001（Settings / `.env`）；问答图 `graph/workflow.py` 与 `workflow_gradio.py`（已有 `interrupt_before=['human_approval']` + `thread_id`） |
| SDD 约束 | **不修改** Spec 功能范围与验收标准；不覆盖其它 Plan；不改评估阈值/路由/top_k |
| 修订说明 | v1.1.0：关闭 D7/D10/D11/硬失败时机分叉；三项核验通过 |

---

## 0. 已拍板决策清单（Locked Decisions）

| ID | 决策 | 来源 |
|----|------|------|
| D1 | 生产耐久后端 **唯一锁定 Postgres**；本迭代 **不**实现 Redis Checkpointer 主路径 | Clarify Q1 |
| D2 | `CHECKPOINT_BACKEND` ∈ {`memory`, `postgres`}；**默认 `memory`**；文档强制生产用 `postgres` 并醒目警告 memory 不可跨重启/跨实例 | Clarify Q4 / AC-S1 / AC-H3 |
| D3 | `CHECKPOINT_BACKEND=postgres` 且连接失败/认证失败/超时：**硬失败**；抛可区分错误（前缀 `[checkpointer-fatal]`）；**禁止**静默改回 `InMemorySaver` | Clarify Q2 / AC-P2 |
| D4 | 非法 `CHECKPOINT_BACKEND` 值：**配置错误硬失败**（加载 Settings / `get_checkpointer()` 时）；不得当成 postgres 成功，也不得偷偷 memory | Spec E-5 |
| D5 | Settings 字段（均外置）：`CHECKPOINT_BACKEND`、**唯一**连接变量 `CHECKPOINT_POSTGRES_URI`、`CHECKPOINT_TTL_SECONDS`（默认 **604800**）、`CHECKPOINT_CONNECT_TIMEOUT_MS`（默认 **3000**）；**不**再拆 host/port 多变量 | AC-S2 / Q3 |
| D6 | 新建 **`utils/checkpointer_factory.py`**：`get_checkpointer()`、`ensure_session_id()`、**`resume_lock(thread_id)` 上下文管理器**（内部 acquire/release）、`SessionExpiredError` / `CheckpointerFatalError` / `ResumeConflictError`；业务图 **禁止**直接 `InMemorySaver()` 散落 | 架构 |
| D7 | `memory` → `InMemorySaver`；`postgres` → **同步 `PostgresSaver`**（包 `langgraph-checkpoint-postgres`）；双入口继续用现有 `graph.astream` / `get_state` / `update_state`（与同步 Saver 配套，**不**改用 AsyncPostgresSaver，**不**按入口分裂 Saver 类型） | D1 / AC-S3 |
| D8 | **本迭代不换 Store**：`InMemoryStore` 保留；人审恢复只依赖 Checkpointer | OoS 收窄 |
| D9 | 会话标识 = `configurable.thread_id`；缺失/空白：`ensure_session_id()` **生成新 UUID** 并写回 + `log.info`；**禁止**复用其它会话；**不**走「拒绝请求」分支 | Clarify Q6 / B-1 |
| D10 | TTL 存储 **唯一**：旁路表/键 `checkpoint_touch(thread_id → updated_at)`（与官方 checkpoint 行分离）；恢复前检查超时 → `SessionExpiredError`，用户文案 **「会话已失效」**；**不**写官方 checkpoint 未文档化元数据字段 | Clarify Q3 / AC-C4 |
| D11 | 并发恢复 **唯一**：`pg_advisory_lock(hashtext(thread_id))`（memory/DurableFake 用进程内 `threading.Lock` 按 thread_id）；拿不到锁 → `ResumeConflictError`，文案 **「会话恢复冲突，请重试」**；**不**依赖 Saver 版本冲突作为主机制 | Clarify Q7 / AC-H4 |
| D12 | `workflow.py` 与 `workflow_gradio.py` **共用** `get_checkpointer()` 编译图；禁止一端 memory、一端 postgres | AC-S3 |
| D13 | **硬失败时机唯一**：`get_checkpointer()` 在 `postgres` 模式内 **即时 ping**；模块加载编译图时调用工厂，ping 失败即抛 `CheckpointerFatalError`（导入/启动失败）；入口仅捕获并回显安全文案，**不得**改回 memory 后继续 | AC-P2 / E-4 |
| D14 | 错误与日志：连接串/口令经 `safe_error_message`；禁止把 `CHECKPOINT_POSTGRES_URI` 原文写入日志或用户回显 | AC-P1 |
| D15 | 跨进程 / 跨实例：凡 `postgres` + 同一 URI，新进程或第二 `compile` 实例读同一 `thread_id` 即可恢复；单测用 **可注入的 DurableFakeSaver**（进程内 dict，跨「新 Graph 实例」存活）证明语义；真实 Postgres **非**合入硬门禁（与 Langfuse D17 同级） | AC-H1 / AC-H2 / DoD |
| D16 | 不改 `interrupt_before=['human_approval']`、不改 `update_state` 人审通过/驳回语义、不改评估阈值 | OoS / BR-6 |
| D17 | 依赖：`requirements.txt` 增加 `langgraph-checkpoint-postgres`（及官方要求的 `psycopg`/`psycopg-pool` 等传递依赖，按包文档最小集）；**不**增加 Redis checkpointer 包 | D1 |
| D18 | Validate：DurableFake + Settings 单测 **必过**；真实 Postgres 冒烟列入 CONFIG 人工清单，非合入硬门禁 | DoD |
| D19 | BR-1：开关 memory/postgres 且无历史态时，同一输入业务答案语义一致（mock 路由集合对比）；有历史态时接续行为按 AC-C2 | AC 语义 |
| D20 | 文档：`docs/CONFIG.md` + `.env.example` 写明 backend、URI、TTL、生产必须 postgres、memory 警告、后端切换不迁移（B-6） | AC-S1 / AC-S2 / B-6 |

---

## 1. 目标与非目标

### 1.1 目标

- `CHECKPOINT_BACKEND=postgres`：短期会话与人审中断写入 Postgres；同 `thread_id` 可跨进程/跨实例恢复。  
- `memory`：保持本地可跑；文档标明不可跨重启恢复。  
- TTL、缺标识、并发冲突、后端失败行为符合 Spec Clarified 决议。

### 1.2 非目标

与 Spec §8 一致；另：**不**持久化 Store；**不**做 Redis 实现；**不**做 Redis↔Postgres 迁移。

---

## 2. 技术选型（全部已锁定）

| 决策 | 选型（终稿） | 理由 |
|------|----------------|------|
| 生产 Checkpointer | **Postgres**（LangGraph PostgresSaver 系） | Clarify Q1；审计友好；共享 URI 即跨实例 |
| 本地 Checkpointer | `InMemorySaver` | Q4 |
| Store | 仍 `InMemoryStore` | D8 |
| 配置 | Settings + env（D5） | cfg-ext |
| TTL | 应用层 `updated_at` + `CHECKPOINT_TTL_SECONDS` | Postgres 无原生 per-thread TTL |
| 并发 | **仅** `pg_advisory_lock`（Fake/memory：进程内锁） | D11 |
| TTL 落点 | **仅**旁路 `checkpoint_touch` | D10 |
| Saver 类型 | **仅**同步 `PostgresSaver` | D7 |
| 测试 | DurableFakeSaver 为合入门禁；实库冒烟 **非门禁**（人工清单） | D15/D18 |

**明确不引入：** Redis Checkpointer、双后端切换开关、静默降级、本迭代 Store 持久化。

---

## 3. 架构

### 3.1 逻辑结构

```
Settings (CHECKPOINT_*)
        │
        ▼
get_checkpointer()
  ├─ memory     → InMemorySaver
  ├─ postgres   → PostgresSaver (+ ping)；失败 → CheckpointerFatalError
  └─ other      → 配置硬失败
        │
        ▼
workflow.py / workflow_gradio.py
  builder.compile(checkpointer=..., store=InMemoryStore, interrupt_before=['human_approval'])
        │
入口 ensure_session_id(configurable)
  → astream / get_state / update_state（人审）
  → 恢复路径：TTL 检查 → resume lock → update_state / astream(None)
  → 写成功后 touch updated_at
```

### 3.2 会话与人审恢复语义

| 概念 | 锁定含义 |
|------|----------|
| 会话标识 | `configurable.thread_id` |
| 进入人审 | 现有 `current_state.next` 非空；checkpoint 已由 LangGraph 写入 |
| 恢复 | 同 `thread_id` + `update_state` + `astream(None, config)`（保持现有入口逻辑） |
| 「跨进程」 | 新 Python 进程 / 新 `compile` + 同一 Postgres URI + 同 thread_id |
| 「跨实例」 | 两进程共享 URI（AC-H2）；语义与跨进程相同，验收不要求真实多机 |

### 3.3 错误类型（用户/运维可见）

| 类型 | 用户可见摘要 | 日志前缀 |
|------|--------------|----------|
| `CheckpointerFatalError` | 「会话存储不可用，请稍后重试或联系运维」 | `[checkpointer-fatal]` |
| `SessionExpiredError` | 「会话已失效」 | `[checkpointer-expired]` |
| `ResumeConflictError` | 「会话恢复冲突，请重试」 | `[checkpointer-conflict]` |

口令不得出现在上述任一通道（D14）。

---

## 4. 配置与文档

| 变量 | 默认 | 说明 |
|------|------|------|
| `CHECKPOINT_BACKEND` | `memory` | `memory` \| `postgres` |
| `CHECKPOINT_POSTGRES_URI` | 空 | postgres 模式必填；空 → 硬失败 |
| `CHECKPOINT_TTL_SECONDS` | `604800` | ≤0 时回退 604800 |
| `CHECKPOINT_CONNECT_TIMEOUT_MS` | `3000` | 连接/探测超时 |

`docs/CONFIG.md`：生产示例使用 `postgres`；memory 段落加粗警告。`.env.example`：占位 URI，无真实口令。

---

## 5. 代码接触面

| 路径 | 变更 | 阶段 |
|------|------|------|
| `utils/settings.py` | Checkpointer 字段 + 非法值硬失败 | P1 |
| `utils/checkpointer_factory.py` | 工厂、TTL、锁、错误类型、DurableFake（测试可导入） | P1 |
| `requirements.txt` | `langgraph-checkpoint-postgres` + 最小驱动 | P1 |
| `graph/workflow.py` | 改用 `get_checkpointer()`；入口 `ensure_session_id`；恢复路径 TTL+锁 | P2 |
| `graph/workflow_gradio.py` | 同上，共用工厂 | P2 |
| `docs/CONFIG.md` / `.env.example` | D20 | P4 |
| `tests/test_settings_checkpointer.py` 等 | 全 AC mock | P1–P4 |

---

## 6. 逐条验收标准覆盖

### 6.1 会话持久化

| Spec | 设计（终稿） | 验证（锁定） |
|------|--------------|--------------|
| **AC-C1** | 测试注入 **DurableFakeSaver**（合入门禁）下 `compile` 后写入；用新 Graph 实例 + 同 saver `get_state` 证明态在 saver 内；实库冒烟仅人工清单 | **单测**（DurableFake） |
| **AC-C2** | 同 `thread_id` 第二次 `astream`/`get_state` 见已有 messages/next | **单测** |
| **AC-C3** | thread A 有态；thread B `get_state` 无 A 的人审/消息 | **单测** |
| **AC-C4** | 写入后把 `updated_at` 拨到 TTL 外 → 恢复抛 `SessionExpiredError`，文案含「会话已失效」 | **单测** |

### 6.2 人审可恢复

| Spec | 设计（终稿） | 验证（锁定） |
|------|--------------|--------------|
| **AC-H1** | DurableFake 上图1 进入 `next` 含 human_approval → 丢弃图1、图2 同 saver 同 thread → `update_state`+继续可完成 | **单测** |
| **AC-H2** | 与 H1 同构：两个 Graph 实例共享同一 DurableFake/URI 即跨「实例」；实多机非门禁 | **单测**（双 compile） |
| **AC-H3** | `memory` + 文档警告；单测仅断言 memory 模式工厂返回 InMemorySaver；文档审查 AC-S1 | **单测** + **文档审查** |
| **AC-H4** | 同 thread 并发两恢复：一成功一 `ResumeConflictError`（第二次 `resume_lock` 失败） | **单测** |

### 6.3 默认、配置与双入口

| Spec | 设计（终稿） | 验证（锁定） |
|------|--------------|--------------|
| **AC-S1** | CONFIG 生产示例 `postgres`；memory 警告句存在 | **文档审查** |
| **AC-S2** | Settings 读 env；源码无真实 URI/口令；`.env.example` 占位 | **单测** + hygiene/文档 |
| **AC-S3** | 双文件均 `get_checkpointer()` + `ensure_session_id` + 恢复路径挂钩 | **源码单测**（读源码断言工厂符号存在且无手写 `InMemorySaver()`） |

### 6.4 安全与失败

| Spec | 设计（终稿） | 验证（锁定） |
|------|--------------|--------------|
| **AC-P1** | 伪造 URI 含 password=secret → 异常/日志无 `secret` | **单测**（caplog） |
| **AC-P2** | `backend=postgres` 且 URI 无效/ping 失败 → `CheckpointerFatalError`；工厂返回值不是 InMemorySaver | **单测** |

### 6.5 边界与异常挂钩

| Spec | 挂钩 |
|------|------|
| B-1 | D9 生成新 UUID |
| B-2 | D10 / AC-C4 |
| B-3 | D11 / AC-H4 |
| B-4 | 不改 only_image 路由；同一 checkpointer |
| B-5 | 不改 langfuse；恢复仍可 start 新 trace |
| B-6 | CONFIG 声明不迁移 |
| E-1/E-2 | D3 + 超时 D5 |
| E-3 | 无 checkpoint 或过期 → 明确失败 |
| E-4 | 写入失败不展示「请 approve」成功态 |
| E-5 | D4 |

---

## 7. 时序

```
启动/导入
  → get_checkpointer()          # D13：postgres 即时 ping
       memory → InMemorySaver
       postgres → PostgresSaver；ping 失败 → CheckpointerFatalError（导入/启动失败）
       其它 → 配置硬失败

请求
  → ensure_session_id           # 缺省则新 UUID
  → get_state
       if next: 读 checkpoint_touch → TTL？
            过期 → SessionExpiredError「会话已失效」
            否则 resume_lock(thread_id)
                 锁失败 → ResumeConflictError
                 成功 → update_state → astream(None) → unlock → touch
       else: astream(新消息) → 若进入人审 → touch
  → 写 checkpoint 失败 → 不展示「请 approve」可恢复成功态
```

---

## 8. 测试与 DoD

| 层级 | 要求 |
|------|------|
| 单元 | AC-C1–C4、H1–H4、S2、P1–P2、D4 非法 backend、TTL 默认、缺 thread_id 生成 |
| 文档 | AC-S1、H3 警告、B-6 |
| 源码 | AC-S3 双入口共用工厂 |
| 回归 | 全量 pytest 绿；不改 jail/filter/langfuse 行为 |
| 实库 | 非硬门禁；CONFIG 人工清单（D18） |

**DoD：** 上表单元+文档+源码 ✅；§11 覆盖勾选。

---

## 9. 实施分期（供 Tasks）

| 阶段 | 内容 | 退出 |
|------|------|------|
| P1 | Settings + factory（memory/postgres/fake）+ 依赖 + S/P/C 基础测 | S2/P1/P2/C1 雏形 |
| P2 | 双 workflow 接工厂；ensure_session_id；TTL+锁挂恢复路径 | H1/H3/S3/C2/C3 |
| P3 | AC-C4、AC-H4、E 类单测补齐 | C4/H4 |
| P4 | CONFIG/.env.example + 全 AC 回归 | DoD |

Tasks ≤3 文件/任务。

---

## 10. 风险与缓解（已选，无「或」）

| 风险 | 缓解 |
|------|------|
| 实库 CI 不稳 | D15/D18 DurableFake 门禁 |
| 双 workflow 漂移 | D12 共用工厂 |
| 静默降级 | D3 硬失败 |
| TTL 与官方 Saver 元数据不齐 | D10 **仅**旁路 `checkpoint_touch` |
| 异步/同步混用 | D7 **仅**同步 `PostgresSaver` |
| 与 Langfuse 纠缠 | B-5：观测独立；不在本 Plan 改 tracing |

---

## 11. Spec 验收追溯总表

| Spec ID | Plan 节 | 设计摘要 | 验证 |
|---------|---------|----------|------|
| AC-C1 | §6.1 | Postgres/Fake 进程外写入 | 单测 |
| AC-C2 | §6.1 | 同 thread 接续 | 单测 |
| AC-C3 | §6.1 | 跨 thread 隔离 | 单测 |
| AC-C4 | §6.1 | TTL → 会话已失效 | 单测 |
| AC-H1 | §6.2 | 新 Graph 实例恢复人审 | 单测 |
| AC-H2 | §6.2 | 双实例共享 saver | 单测 |
| AC-H3 | §6.2 | memory + 文档警告 | 单测+文档 |
| AC-H4 | §6.2 | 恢复互斥/冲突 | 单测 |
| AC-S1 | §6.3 | CONFIG 生产 postgres + 警告 | 文档 |
| AC-S2 | §6.3 | Settings 外置 | 单测+文档 |
| AC-S3 | §6.3 | 双入口共用工厂 | 源码单测 |
| AC-P1 | §6.4 | 口令不泄 | 单测 |
| AC-P2 | §6.4 | postgres 失败硬失败 | 单测 |
| B-1–B-6 | §6.5 | 全挂钩 | 单测/文档 |
| E-1–E-5 | §6.5 | 全挂钩 | 单测 |

**覆盖计数：主 AC 13/13**（C1–C4、H1–H4、S1–S3、P1–P2）；边界/异常均有挂钩。

---

## 12. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-13 | 首版 Locked；逐条覆盖 AC |
| 1.1.0 | 2026-12-13 | 关闭 D7/D10/D11/D13 时机与 API 形态分叉；三项核验通过 |

---

## 13. 三项核验（v1.1.0）

| # | 检查项 | 结果 | 说明 |
|---|--------|------|------|
| 1 | Spec 每条验收标准均有对应设计 | **通过** | 主 AC 13/13 见 §6+§11；B/E 见 §6.5 |
| 2 | 无「待定」或并行可选方案 | **通过** | Postgres 唯一；同步 PostgresSaver；旁路 TTL；advisory lock；缺 ID 只生成；硬失败在工厂 ping |
| 3 | 任意两决策无矛盾 | **通过** | 默认 memory ≠ 生产推荐 postgres（文档强制）；persist 失败不降级；H1/H2 用 Fake「新实例」作等价 |

---

**下一步（SDD）：** 按 `docs/tasks-checkpointer.md`（T01–T11）检查后 Implement → Validate。
