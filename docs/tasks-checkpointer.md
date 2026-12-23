# Tasks：持久化 Checkpointer（会话与人审可恢复）

| 项 | 内容 |
|----|------|
| 任务清单 ID | TASKS-CHK-PERSIST-001 |
| 版本 | 1.0.1 |
| 对应 Plan | `docs/plan-checkpointer.md` **v1.1.0（Locked）** |
| 对应 Spec | `docs/spec-checkpointer.md` **v1.1.0（Clarified）** |
| 约定 | 每任务 ≤3 个文件；仅实现 Plan 已写方案；禁止改业务路由/评估阈值/检索 top_k；不覆盖其它 `docs/tasks*.md` |
| 路径前缀 | 代码相对 `代码/Multimodal_RAG/`（`requirements.txt` 在 `代码/`）；文档相对仓库 `docs/`；`.env.example` 在 `代码/Multimodal_RAG/` |

**执行顺序：** 按 Task ID 数字序；有依赖须先完成依赖。

**阶段对照：** T01–T03 → Plan P1；T04–T05 → P2；T06–T08 → P3；T09–T11 → P4。

---

## Task T01 — 锁定 Postgres Checkpointer 依赖

**任务名称：** 将 `langgraph-checkpoint-postgres` 写入依赖清单  

**计划依据：** Plan D1、D17、§2、§5 `requirements.txt`  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/requirements.txt`

**实施内容：**
- 增加 `langgraph-checkpoint-postgres`（及包文档要求的最小驱动，如 `psycopg[binary]` / `psycopg-pool`，按官方安装说明最小集）。
- **不**增加 Redis checkpointer 相关包。
- 不删除、不升级无关大型依赖。

**完成标准：**
- `requirements.txt` 可检索到 `langgraph-checkpoint-postgres`。
- 无 `langgraph-checkpoint-redis` 或同类 Redis checkpointer 包名。

**验证命令：**
```bash
grep -n "langgraph-checkpoint-postgres" "代码/requirements.txt"
grep -n "checkpoint-redis\|RedisSaver" "代码/requirements.txt" && exit 1 || true
```

**禁止扩展范围：**
- 禁止借机大范围整理依赖树。
- 禁止引入 Redis Checkpointer、第二套编排运行时。

---

## Task T02 — Settings Checkpointer 字段

**任务名称：** 扩展 Settings 以支持 Checkpointer 模式与 Postgres/TTL 配置  

**计划依据：** Plan D2、D4、D5、§4；Spec AC-S2、E-5  

**依赖任务：** 无（依赖已落地 cfg-ext Settings）  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/settings.py`
2. `代码/Multimodal_RAG/tests/test_settings_checkpointer.py`（新建）

**实施内容：**
- 新增字段：`checkpoint_backend`（`CHECKPOINT_BACKEND`，默认 `memory`）、`checkpoint_postgres_uri`（`CHECKPOINT_POSTGRES_URI`，空=未配置）、`checkpoint_ttl_seconds`（默认 `604800`）、`checkpoint_connect_timeout_ms`（默认 `3000`）。
- `CHECKPOINT_BACKEND` 仅允许 `memory` / `postgres`（大小写归一为小写）；**其它值在 Settings 加载时硬失败**（抛可区分配置错误，不得静默改成 memory）。
- `checkpoint_ttl_seconds` ≤0 或非法 → 回退 `604800`；`checkpoint_connect_timeout_ms` 非法或非正 → 回退 `3000`；URI `strip`，空串=未配置。
- 单测：默认 memory；合法 postgres；非法 backend 硬失败；TTL/timeout 回退；空 URI 为 None/空。

**完成标准：**
- 字段可经 `get_settings()` 读取；非法 backend 单测通过；默认符合 D2/D5。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_checkpointer.py -q
```

**禁止扩展范围：**
- 禁止实现 `checkpointer_factory` 或改 workflow。
- 禁止拆成 host/port/user/password 多变量（D5 单一 URI）。
- 禁止改其它无关密钥字段语义。

---

## Task T03 — checkpointer_factory 核心（memory / Fake / TTL / 锁）

**任务名称：** 新建统一 Checkpointer 工厂与 DurableFake、TTL touch、resume_lock  

**计划依据：** Plan D3、D6、D7、D9、D10、D11、D13、D14、D15、§3；Spec AC-C1、AC-H3、AC-P1、AC-P2、B-1  

**依赖任务：** T01、T02  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/checkpointer_factory.py`（新建）
2. `代码/Multimodal_RAG/tests/test_checkpointer_factory.py`（新建）

**实施内容：**
- 实现错误类型：`CheckpointerFatalError`、`SessionExpiredError`、`ResumeConflictError`（含 Plan §3.3 用户可见文案与日志前缀约定）。
- 实现 `ensure_session_id(configurable: dict) -> str`：缺/空白 `thread_id` 则生成 UUID 写回并 `log.info`。
- 实现进程内 **`DurableFakeSaver`**（可注入，跨「新 Graph 实例」共享同一 dict 存储），供单测证明非「仅旧进程局部变量」。
- 实现旁路 **`checkpoint_touch`**：`touch(thread_id)` / `assert_not_expired(thread_id)`；过期 → `SessionExpiredError`（「会话已失效」）；memory/Fake 用进程内 dict 即可。
- 实现 **`resume_lock(thread_id)`** 上下文管理器（Plan D11）：
  - `memory` / DurableFake：**进程内** `threading.Lock`（按 thread_id）；
  - `postgres`：**`pg_advisory_lock(hashtext(thread_id))`**（经同一 URI 连接；单测可用 mock 连接断言调用了 advisory lock，不要求实库）；
  - 拿不到锁 → `ResumeConflictError`（「会话恢复冲突，请重试」）。
- 实现 `get_checkpointer(*, saver=None)`：`memory` → `InMemorySaver`；可注入 `saver` 覆盖（测实用）；`postgres` → 同步 **`PostgresSaver`**（`_build_postgres_saver()` + ping；无实库时用 mock/patch），**失败不得返回 InMemorySaver**。
- `postgres` + 缺 URI 或 ping 失败 → `CheckpointerFatalError` + `[checkpointer-fatal]`；日志经 `safe_error_message`，URI 口令不得出现在日志（AC-P1）。
- 单测至少：默认 memory；ensure_session_id；DurableFake 跨两实例可读；touch 过期；resume_lock 冲突；postgres 无效 URI → Fatal 且非 InMemory；假 password 不进 caplog。

**完成标准：**
- `tests/test_checkpointer_factory.py` 全部通过。
- 模块可 import；无业务图硬依赖。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_checkpointer_factory.py -q
```

**禁止扩展范围：**
- 禁止修改 `workflow.py` / `workflow_gradio.py`（留给 T04/T05）。
- 禁止实现 Redis Checkpointer。
- 禁止改 Store 为持久化实现（D8）。
- 禁止接入实网 Postgres 作为本任务通过条件。

---

## Task T04 — CLI workflow 接入工厂与恢复闸门

**任务名称：** 在 `workflow.py` 使用 `get_checkpointer` 并挂 TTL/锁/会话标识  

**计划依据：** Plan D9、D10、D11、D12、D13、D16、§7；Spec AC-C2、AC-H1、AC-S3、E-3、E-4  

**依赖任务：** T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow.py`

**实施内容：**
- 删除模块级手写 `InMemorySaver()`；改为 `checkpointer = get_checkpointer()` 再 `compile`。
- **保留** `InMemoryStore` 与 `interrupt_before=['human_approval']`；不改人审通过/驳回与评估阈值。
- 入口（`execute_graph` 或等价）调用 `ensure_session_id` 写回 `config["configurable"]`。
- 恢复路径（`current_state.next` 非空）：先 `assert_not_expired(thread_id)`，再 `with resume_lock(thread_id):` 内执行既有 `update_state` + `astream(None, …)`；成功后 `touch`。
- 新对话路径在可能进入人审并成功推进后 `touch`。
- 捕获 `SessionExpiredError` / `ResumeConflictError` / `CheckpointerFatalError`，向用户返回安全文案；**写失败时不得展示「请 approve」成功可恢复态**（E-4）。
- 不引入 Callback/第二套图。

**完成标准：**
- 源码可见 `get_checkpointer`、`ensure_session_id`、`resume_lock`、`assert_not_expired`/`touch`（或工厂等价 API 名）。
- 无手写 `InMemorySaver()`。
- `interrupt_before=['human_approval']` 仍在。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && rg -n "get_checkpointer|ensure_session_id|resume_lock|InMemorySaver" graph/workflow.py
```

**禁止扩展范围：**
- 禁止本任务修改 `workflow_gradio.py`。
- 禁止改路由、top_k、评估阈值、人审文案业务含义（可加错误返回分支）。
- 禁止持久化 Store。

---

## Task T05 — Gradio workflow 对齐接入

**任务名称：** 在 `workflow_gradio.py` 接入同一 Checkpointer 工厂与恢复闸门  

**计划依据：** Plan D12、AC-S3；Spec B 双入口  

**依赖任务：** T03、T04（与 CLI 模式对齐）  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow_gradio.py`

**实施内容：**
- 与 T04 相同：`get_checkpointer()` 编译；`ensure_session_id`；恢复路径 TTL + `resume_lock` + `touch`；错误安全回显。
- 共用 `utils/checkpointer_factory`，禁止复制第二套 TTL/锁逻辑。
- 保留 `InMemoryStore` 与人审中断点；不改 Gradio UI 大布局。

**完成标准：**
- 源码含 `get_checkpointer` / `ensure_session_id` / `resume_lock`；无手写 `InMemorySaver()`。
- 与 CLI 节点中断配置一致（`interrupt_before` 含 `human_approval`）。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && rg -n "get_checkpointer|ensure_session_id|resume_lock|InMemorySaver" graph/workflow_gradio.py
```

**禁止扩展范围：**
- 禁止大改 Gradio UI。
- 禁止改评估阈值或检索逻辑。
- 禁止引入 Redis。

---

## Task T06 — 会话 AC 单测（C1–C3）

**任务名称：** 用 DurableFake 覆盖会话写入、接续与隔离  

**计划依据：** Plan §6.1 AC-C1–C3、D15；Spec AC-C1、AC-C2、AC-C3  

**依赖任务：** T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_checkpointer_ac_session.py`（新建）
2. `代码/Multimodal_RAG/utils/checkpointer_factory.py`（仅当单测需导出/微调 Fake API，禁止改行为语义）

**实施内容：**
- **AC-C1：** DurableFake 上 compile 简单图或使用工厂提供的最小可 checkpoint 图辅助；写入后 **新 Graph 实例** + 同 Fake `get_state` 仍可见状态。
- **AC-C2：** 同 `thread_id` 第二次读取可见已保存短期状态（messages 或 next 非空等可观测信号）。
- **AC-C3：** thread A 有态；thread B 不得读到 A 的状态。
- 不依赖真实 Postgres。

**完成标准：**
- 上述三条 AC 对应测试函数全部通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_checkpointer_ac_session.py -q
```

**禁止扩展范围：**
- 禁止改生产 workflow 业务节点逻辑（应用 Fake 独立小图或现有图+注入 saver）。
- 禁止把实库作为本任务门禁。

---

## Task T07 — 人审恢复与并发 AC 单测（H1/H2/H4）

**任务名称：** 覆盖跨实例人审恢复与恢复锁冲突  

**计划依据：** Plan §6.2 AC-H1、AC-H2、AC-H4、D11、D15、D16  

**依赖任务：** T03、T06（可复用 Fake/小图模式）  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_checkpointer_ac_human.py`（新建）
2. `代码/Multimodal_RAG/utils/checkpointer_factory.py`（仅测试辅助导出，禁止改 Spec 语义）

**实施内容：**
- **AC-H1 / AC-H2：** Fake 上图1 进入可恢复中断（`next` 非空或等价）；丢弃图1；图2 同 Fake 同 `thread_id` 可 `update_state`/继续（可用最小含 `interrupt_before` 的图，不必跑通真实 LLM——mock 节点即可）。
- **AC-H4：** 同 `thread_id` 下第二次 `resume_lock` 失败抛 `ResumeConflictError`，文案含「会话恢复冲突」。
- 断言未改人审 approve/rejected 语义（若测到 update_state，值仍为既有约定）。

**完成标准：**
- H1/H2/H4 对应测试全部通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_checkpointer_ac_human.py -q
```

**禁止扩展范围：**
- 禁止改评估阈值或 `human_approval` 产品规则。
- 禁止要求真实多机或真实 Postgres。

---

## Task T08 — TTL 与安全失败 AC 单测（C4/P1/P2/E）

**任务名称：** 补齐过期会话与硬失败/脱敏单测  

**计划依据：** Plan §6.1 AC-C4、§6.4 AC-P1/P2、D3、D4、D10、D14；Spec E-1–E-5  

**依赖任务：** T02、T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_checkpointer_ac_ttl_safety.py`（新建）

**实施内容：**
- **AC-C4：** touch 后拨回过期时间戳 → `assert_not_expired` / 恢复闸门抛 `SessionExpiredError`，文案含「会话已失效」。
- **AC-P2：** `CHECKPOINT_BACKEND=postgres` + 无效 URI → `CheckpointerFatalError`；结果不是 `InMemorySaver`。
- **AC-P1：** 异常/日志路径不含 URI 中的假口令明文。
- 非法 backend（若未在 T02 覆盖）再断言硬失败。
- **E-3：** 对不存在的 `thread_id` 调用恢复闸门/`get_state` 辅助时须明确失败（无「空白成功人审」）；可在本文件用 Fake 小图或工厂 API 断言。

**完成标准：**
- 本文件测试全部通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_checkpointer_ac_ttl_safety.py -q
```

**禁止扩展范围：**
- 禁止改 workflow（除非发现 T04 未暴露可测钩子——则回 T04，不在本任务改业务）。
- 禁止静默降级逻辑。

---

## Task T09 — 双入口源码门禁（AC-S3）

**任务名称：** 断言 CLI/Gradio 均走工厂且无手写 InMemorySaver  

**计划依据：** Plan AC-S3、D12  

**依赖任务：** T04、T05  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_checkpointer_dual_entry_source.py`（新建）

**实施内容：**
- 读取 `graph/workflow.py` 与 `graph/workflow_gradio.py` 文本：
  - 均含 `get_checkpointer`、`ensure_session_id`、`resume_lock`（或 Plan 锁定的等价符号）；
  - 均 **不含** 手写 `InMemorySaver(` 实例化；
  - 均仍含 `interrupt_before` 与 `human_approval`。

**完成标准：**
- 源码断言测试通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_checkpointer_dual_entry_source.py -q
```

**禁止扩展范围：**
- 禁止在本任务修改 workflow 实现（失败则回 T04/T05）。
- 禁止改其它 Spec 文档。

---

## Task T10 — CONFIG 与 .env.example 文档

**任务名称：** 文档化 Checkpointer 配置、生产推荐与 memory 警告  

**计划依据：** Plan D2、D20、AC-S1、AC-H3、B-6  

**依赖任务：** T02（字段名已定）  

**允许修改的文件：**
1. `docs/CONFIG.md`
2. `代码/Multimodal_RAG/.env.example`

**实施内容：**
- CONFIG 增加 Checkpointer 节：`CHECKPOINT_BACKEND` / `CHECKPOINT_POSTGRES_URI` / `CHECKPOINT_TTL_SECONDS` / `CHECKPOINT_CONNECT_TIMEOUT_MS`。
- **生产推荐 `postgres`**；`memory` 段落实醒目警告：不可跨重启/跨实例恢复。
- 声明 Redis↔Postgres **不**自动迁移旧会话（B-6）。
- 可附「真实 Postgres 冒烟」人工勾选（非实现分叉，D18）。
- `.env.example` 增加占位项，**无真实口令**。

**完成标准：**
- 文档含生产 postgres 推荐与 memory 警告句。
- `.env.example` 含上述变量占位。

**验证命令：**
```bash
rg -n "CHECKPOINT_|postgres|不可跨|会话已失效|不.*迁移" docs/CONFIG.md
rg -n "CHECKPOINT_" "代码/Multimodal_RAG/.env.example"
```

**禁止扩展范围：**
- 禁止改 Spec/Plan/Tasks 正文结构以外的其它能力文档大段重写。
- 禁止写入真实连接串或口令。

---

## Task T11 — 全量回归与 AC 子集门禁

**任务名称：** 跑通 Checkpointer 相关单测与全量 pytest  

**计划依据：** Plan §8 DoD、D18、D19；Spec 回归不破坏既有能力  

**依赖任务：** T01–T10  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_checkpointer_ac_combo.py`（新建，可选：汇总 smoke 或 BR-1 mock 开关语义）
2. （仅当失败为纯测试/小钩子）`代码/Multimodal_RAG/utils/checkpointer_factory.py`
3. （仅当失败为纯测试/小钩子）`代码/Multimodal_RAG/tests/test_checkpointer_factory.py`

**实施内容：**
- 运行所有 `tests/test_checkpointer*.py` 与 `test_settings_checkpointer.py`。
- 运行全量 `tests/`，确保 jail/filter/langfuse/cfg-ext 既有用例仍绿。
- 若需 BR-1：mock 下 memory/postgres（Fake）无历史态时业务返回一致（可选一条）。
- 失败则按纯编码修复；若暴露 Spec/Plan 缺口则停止并上报，不擅自改 Spec。

**完成标准：**
- Checkpointer 相关测试全绿；全量 `pytest tests/` 全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_checkpointer.py tests/test_checkpointer_factory.py tests/test_checkpointer_ac_session.py tests/test_checkpointer_ac_human.py tests/test_checkpointer_ac_ttl_safety.py tests/test_checkpointer_dual_entry_source.py tests/test_checkpointer_ac_combo.py -q
cd "代码/Multimodal_RAG" && python -m pytest tests/ -q
```

**禁止扩展范围：**
- 禁止借回归重构无关模块。
- 禁止把真实 Postgres 设为合入硬门禁。
- 禁止回退静默 memory 降级。

---

## 任务依赖图（DAG）

```
T01 ──┐
      ├──► T03 ──┬──► T04 ──► T05 ──► T09 ──┐
T02 ──┘          ├──► T06 ──► T07          ├──► T11
                 └──► T08                   │
T02 ────────────────────────► T10 ──────────┘
```

---

## 与 Spec AC 映射（追溯）

| Spec AC | 主要任务 |
|---------|----------|
| AC-C1 | T03、T06 |
| AC-C2 | T04、T06 |
| AC-C3 | T06 |
| AC-C4 | T03、T08 |
| AC-H1 | T04、T07 |
| AC-H2 | T07 |
| AC-H3 | T03、T10 |
| AC-H4 | T03、T07 |
| AC-S1 | T10 |
| AC-S2 | T02、T10 |
| AC-S3 | T04、T05、T09 |
| AC-P1 | T03、T08 |
| AC-P2 | T03、T08 |

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-13 | 首版：T01–T11，对齐 Plan v1.1.0 |
| 1.0.1 | 2026-12-13 | 三项检查：补 T03 `pg_advisory_lock`；T08 E-3 改为必测 |

---

## 三项检查记录（v1.0.1）

| # | 检查项 | 结果 |
|---|--------|------|
| 1 | 每项含计划依据、依赖、文件范围、完成标准、验证命令 | **通过**（T01–T11；文件范围=`允许修改的文件`） |
| 2 | 依赖为有向无环 | **通过**（见 DAG；无环） |
| 3 | 技术方案均可追溯 Spec/Plan | **通过**（v1.0.1 已对齐 D11/E-3） |

**下一步（SDD）：** Implement（按 T01→T11）。
