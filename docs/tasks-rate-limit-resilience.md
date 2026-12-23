# Tasks：API 限流与背压；关键依赖超时/重试

| 项 | 内容 |
|----|------|
| 任务清单 ID | TASKS-RATE-RESILIENCE-001 |
| 版本 | **1.0.2** |
| 对应 Plan | `docs/plan-rate-limit-resilience.md` **v1.0.2（Locked）** |
| 对应 Spec | `docs/spec-rate-limit-resilience.md` **v1.1.0（Clarified）** |
| 约定 | 每任务 ≤3 个文件；仅实现 Plan 已写方案；禁止改评估路由阈值/人审语义/Jail/Filter/Checkpointer/Intent 路由表/CTX 记忆语义；不覆盖其它 `docs/tasks*.md`；AC-G3 本迭代 **N/A** |
| 路径前缀 | 代码相对 `代码/Multimodal_RAG/`；文档相对仓库 `docs/`；`.env.example` 在包根 |

**执行顺序：** 按 Task ID 数字序；有依赖须先完成依赖。

**阶段对照：** T01 → Plan P1；T02–T03 → P2；T04–T06 → P3；T07–T12 → P4；T13 → P5；T14 → P6。

---

## Task T01 — Settings RATE_/DEP_* 配置

**任务名称：** 扩展 Settings 支持全局并发、用户速率、依赖超时与重试参数  

**计划依据：** Plan D1–D4、D15（`DEP_RETRY_BACKOFF_MS`）、§4；Spec AC-C1、AC-C2  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/settings.py`
2. `代码/Multimodal_RAG/tests/test_settings_rate_resilience.py`（新建）

**实施内容：**
- 新增字段与默认：`RATE_LIMIT_GLOBAL_CONCURRENCY=8`、`RATE_LIMIT_USER_MAX=10`、`RATE_LIMIT_USER_WINDOW_SECONDS=60`、`DEP_TIMEOUT_LLM_MS=60000`、`DEP_TIMEOUT_EMBED_MS=30000`、`DEP_TIMEOUT_MILVUS_MS=10000`、`DEP_TIMEOUT_WEB_MS=15000`、`DEP_MAX_RETRIES=2`、`DEP_RETRY_BACKOFF_MS=200`。
- 非法/非正（除 `DEP_MAX_RETRIES` 允许 0）：回退各自默认 + `logging.warning` 前缀 `[rate-config]`。
- `DEP_MAX_RETRIES`：负/非数回退 2；**0 合法**。
- 单测：默认、合法覆盖、非法回退、`DEP_MAX_RETRIES=0`。

**完成标准：**
- `get_settings()` 可读上述字段；单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_rate_resilience.py -q
```

**禁止扩展范围：**
- 禁止实现 AdmissionController / resilient_call / 入口挂载。
- 禁止改 INTENT_* / CTX_* / CHECKPOINT_* / LANGFUSE_* 语义。

---

## Task T02 — AdmissionController 准入控制

**任务名称：** 实现进程内全局并发信号量与按用户滑动窗口速率限制  

**计划依据：** Plan D5–D11、D22；Spec AC-G1、AC-G2、AC-U1、AC-U2、BR-9、E-7  

**依赖任务：** T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/admission_control.py`（新建）
2. `代码/Multimodal_RAG/tests/test_admission_control.py`（新建）

**实施内容：**
- `AdmissionController` 单例（可 `reset_for_tests()`）：`try_enter(user_id) -> AdmissionTicket`；失败抛 `RateLimitedError(reason=user_rate|global_concurrency)`。
- 顺序锁定（D8）：规范化 user → 用户速率（滑动窗口）→ `BoundedSemaphore.acquire(blocking=False)` → 发放 ticket。
- `ticket.release()` 释放信号量；速率窗口只计成功 `try_enter`。
- 控制器内部未捕获异常路径：fail-closed → `RateLimitedError(reason=controller_fault)` + 日志 `[rate-limit] reason=controller_fault`。
- **不**实现排队。
- 单测：G 占满拒绝；用户 R+1 拒绝；A 触限不影响 B；fail-closed；文案常量可被上层使用（本任务可导出 `OVERLOAD_USER_MESSAGE = "系统繁忙，请稍后再试。"`）。

**完成标准：**
- 可 import；AC-G1/G2/U1/U2 相关单测全绿；无排队代码路径。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_admission_control.py -q
```

**禁止扩展范围：**
- 禁止改 workflow / Gradio。
- 禁止引入 Redis 或有界队列。

---

## Task T03 — run_qa_guarded 入口包装

**任务名称：** 实现双入口共用的 `run_qa_guarded`  

**计划依据：** Plan D12、D13、D9、D10、D21；Spec AC-S1、AC-G2、AC-R3、E-1  

**依赖任务：** T02、T07  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/qa_entry.py`（新建）
2. `代码/Multimodal_RAG/tests/test_qa_entry.py`（新建）

**实施内容：**
- `run_qa_guarded(user_id, runner)`：`try_enter` → `try: return runner()` → `finally: ticket.release()`。
- **`run_qa_guarded_async(user_id, arunner)`**：同上，但 `await arunner()`（供 `execute_graph`）。
- **`admit_or_reject(user_id) -> AdmissionTicket | str`**：供 Gradio async generator；返回 ticket 或过载文案字符串（Plan D12）。
- 捕获 `RateLimitedError` / 依赖异常文案规则同 Plan D9/D21。
- 单测：同步成功/限流/耗尽/释放；`run_qa_guarded_async` 成功；`admit_or_reject` 过载返回 str。

**完成标准：**
- 函数可 import；单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_qa_entry.py -q
```

**禁止扩展范围：**
- 禁止在本任务改 `workflow.py` / `workflow_gradio.py`。
- 禁止删除人审相关逻辑（本文件不含图编译）。

---

## Task T04 — CLI 入口挂载 guarded

**任务名称：** 将 `execute_graph` 纳入 `run_qa_guarded`  

**计划依据：** Plan D12、D13；Spec AC-S1、AC-G1、AC-P1、B-5、B-6  

**依赖任务：** T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow.py`
2. `代码/Multimodal_RAG/tests/test_rate_cli_entry_wire.py`（新建）

**实施内容：**
- 在 `execute_graph` 最外层用 `run_qa_guarded_async(user_id, arunner)` 包裹实际 astream/图执行；`user_id` 取自既有 config/`user` 语义（与 Filter 一致，不放宽）。
- **不**删除、不绕过 `interrupt_before` / 人审恢复分支。
- 短路径意图仍走同一入口（不另开旁路）。
- 单测：源码或行为断言 `execute_graph` 调用链含 `run_qa_guarded`；`interrupt_before` 仍存在于图编译配置。

**完成标准：**
- CLI 入口经 guarded；人审中断配置仍在；单测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_rate_cli_entry_wire.py -q
```

**禁止扩展范围：**
- 禁止改评估阈值、Intent 路由表、CTX prepare 语义。
- 禁止本任务改 Gradio 文件。

---

## Task T05 — Gradio 入口挂载 guarded

**任务名称：** 将 Gradio `submit_llm` 纳入 `run_qa_guarded`  

**计划依据：** Plan D12；Spec AC-S1  

**依赖任务：** T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow_gradio.py`
2. `代码/Multimodal_RAG/tests/test_rate_gradio_entry_wire.py`（新建）

**实施内容：**
- 在 `submit_llm` 入口调用 `admit_or_reject(user_id)`；过载则 append 文案并 yield 后 return；成功则 `try/finally: ticket.release()` 包裹原逻辑；`user_id` 取 configurable `user_name`。
- **不**删除 Gradio 侧 `interrupt_before`。
- 单测：源码门禁断言存在 `admit_or_reject`（来自 `qa_entry`）。

**完成标准：**
- Gradio 入口经同一准入模块；单测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_rate_gradio_entry_wire.py -q
```

**禁止扩展范围：**
- 禁止本任务改 `workflow.py`。
- 禁止引入新 HTTP 框架。

---

## Task T06 — 双入口一致与人审并存门禁

**任务名称：** 断言 CLI/Gradio 均 guarded 且人审中断保留  

**计划依据：** Plan D12、D13、D25；Spec AC-S1、AC-P1  

**依赖任务：** T04、T05  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_rate_dual_entry_gates.py`（新建）

**实施内容：**
- 源码级：`workflow.py` 含 `run_qa_guarded_async`；`workflow_gradio.py` 含 `admit_or_reject`。
- 源码级：至少一个入口的图编译仍含 `interrupt_before`（与现网人审一致）。
- 不得在本任务改生产代码（仅测试）；若失败则停并回报，由 T04/T05 纯编码回修。

**完成标准：**
- 门禁单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_rate_dual_entry_gates.py -q
```

**禁止扩展范围：**
- 禁止本任务修改任何非测试生产文件。
- 禁止弱化人审为「去掉 interrupt」。

---

## Task T07 — resilient_call 超时与有界重试

**任务名称：** 实现统一依赖调用包装：超时、可重试判定、耗尽错误  

**计划依据：** Plan D14–D16、D22；Spec AC-T1…T4（机制）、AC-R1、AC-R2、AC-R3、E-3、E-4、E-5  

**依赖任务：** T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/resilient_call.py`（新建）
2. `代码/Multimodal_RAG/tests/test_resilient_call.py`（新建）

**实施内容：**
- 定义 `DependencyTimeoutError`、`DependencyExhaustedError(cause=...)`。
- `resilient_call(fn, *, timeout_ms, max_retries, dep_name, is_retryable=None)`：`ThreadPoolExecutor` + `future.result(timeout=timeout_ms/1000)`；超时 → `DependencyTimeoutError`。
- 默认 `is_retryable` 按 D16：429 / 5xx / `DependencyTimeoutError` → True；401/403/unauthorized/invalid api / 已知校验类 → False；其它 False。
- 额外重试 ≤ `max_retries`；间隔 `DEP_RETRY_BACKOFF_MS`（传入或读 settings）；耗尽抛 `DependencyExhaustedError`；日志 `[dep-timeout]` / `[dep-retry]` / `[dep-exhausted]`。
- 单测：慢函数超时；429 重试次数=1+N；401 只调用 1 次；成功不重试；耗尽类型正确。

**完成标准：**
- 模块可 import；R1/R2/超时单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_resilient_call.py -q
```

**禁止扩展范围：**
- 禁止本任务改 embeddings / tools / workflow。
- 禁止无限重试或无超时路径。

---

## Task T08 — invoke_llm_resilient

**任务名称：** 在 my_llm 增加 LLM 弹性调用入口  

**计划依据：** Plan D17；Spec AC-T1  

**依赖任务：** T07  

**允许修改的文件：**
1. `代码/Multimodal_RAG/my_llm.py`
2. `代码/Multimodal_RAG/tests/test_invoke_llm_resilient.py`（新建）

**实施内容：**
- 新增 `invoke_llm_resilient(llm, messages, **kwargs)`：内部 `resilient_call(lambda: llm.invoke(messages, **kwargs), timeout_ms=DEP_TIMEOUT_LLM_MS, max_retries=DEP_MAX_RETRIES, dep_name="llm")`。
- 单测：Mock llm.invoke 慢/429/成功路径（不打实网）。

**完成标准：**
- 函数可被业务 import；单测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_invoke_llm_resilient.py -q
```

**禁止扩展范围：**
- 禁止本任务改图节点文件。
- 禁止把实网 LLM 设为硬门禁。

---

## Task T09 — 双 workflow 生产 LLM 改走弹性包装

**任务名称：** CLI/Gradio 图内生产 LLM `invoke` 改为 `invoke_llm_resilient`  

**计划依据：** Plan D17；Spec AC-T1、AC-S1  

**依赖任务：** T08、T04、T05  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow.py`
2. `代码/Multimodal_RAG/graph/workflow_gradio.py`
3. `代码/Multimodal_RAG/tests/test_rate_llm_wire_workflows.py`（新建）

**实施内容：**
- 将两文件中生产路径上的 `llm*.invoke` / `get_multimodal_llm().invoke` / `chain.invoke`（若底层为 LLM）改为经 `invoke_llm_resilient`（保持原 messages/入参语义）。
- Fake/测试注入路径若存在则保持可绕过（不破坏既有 Fake 测）。
- 源码门禁：关键 chatbot 节点不再直接裸 `invoke`（允许 resilient 包装内调用）。

**完成标准：**
- 两入口生产 LLM 调用经包装；门禁测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_rate_llm_wire_workflows.py -q
```

**禁止扩展范围：**
- 禁止改路由条件与评估阈值。
- 禁止本任务改 intent/prepare 文件（见 T10）。

---

## Task T10 — intent / prepare_context 生产 LLM 改走弹性包装

**任务名称：** 意图分类与上下文摘要的生产 LLM 调用改走 `invoke_llm_resilient`  

**计划依据：** Plan D17、D25；Spec AC-T1、BR-7  

**依赖任务：** T08  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/intent_node.py`
2. `代码/Multimodal_RAG/graph/prepare_context_node.py`
3. `代码/Multimodal_RAG/tests/test_rate_llm_wire_intent_ctx.py`（新建）

**实施内容：**
- 生产 `llm.invoke` 改为 `invoke_llm_resilient`；**保留** FakeIntentClassifier / Fake 摘要器可测路径不变。
- 不改变 Intent 路由表与 CTX 预算语义。
- 源码/行为门禁：生产分支引用 `invoke_llm_resilient`。

**完成标准：**
- 两节点生产路径经包装；既有 intent/ctx Fake 测仍应可随后回归通过；本任务门禁测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_rate_llm_wire_intent_ctx.py -q
```

**禁止扩展范围：**
- 禁止改 `INTENT_ROUTE_TABLE` / CTX 窗口默认语义。
- 禁止删除 Fake 注入点。

---

## Task T11 — 嵌入路径 resilient 并删除无限 sleep

**任务名称：** 嵌入调用包 `resilient_call`；移除无上限 `time.sleep` 限速  

**计划依据：** Plan D18；Spec AC-T2、BR-3  

**依赖任务：** T07  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/embeddings_utils.py`
2. `代码/Multimodal_RAG/tests/test_rate_embeddings_resilient.py`（新建）

**实施内容：**
- `call_dashscope_once`（及对外嵌入入口）经 `resilient_call`（`DEP_TIMEOUT_EMBED_MS`）。
- **删除** `FixedWindowRateLimiter.acquire` 中无上限窗口 `time.sleep` 作为唯一限速；超限/429 仅依赖 resilient 有界重试。
- 单测：源码断言该文件限速路径无阻塞长 `time.sleep`；Fake 超时/429 行为符合有界重试。

**完成标准：**
- 嵌入路径有超时/有界重试；无无限 sleep 限速；单测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_rate_embeddings_resilient.py -q
```

**禁止扩展范围：**
- 禁止改 path jail / 图片 base64 安全语义。
- 禁止引入新的无限等待限速器。

---

## Task T12 — Milvus 与联网调用包 resilient

**任务名称：** `search_context` / `my_search` / 检索节点关键 sync 调用包 `resilient_call`  

**计划依据：** Plan D19、D20；Spec AC-T3、AC-T4、B-4  

**依赖任务：** T07  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/tools.py`
2. `代码/Multimodal_RAG/graph/search_node.py`
3. `代码/Multimodal_RAG/tests/test_rate_milvus_web_resilient.py`（新建）

**实施内容：**
- `search_context` 内 `hybrid_search`（及同文件关键 sync Milvus）包 `resilient_call`（`DEP_TIMEOUT_MILVUS_MS`）（Plan D19）。
- `search_node` 内 sync `hybrid_search` 同样包装（Plan D19「关键 sync Milvus」；问答检索主路径）。
- `my_search` / 智谱联网调用包 `resilient_call`（`DEP_TIMEOUT_WEB_MS`）；联网关闭时不强制执行联网路径（Plan D20 / Spec B-4）。
- **本任务覆盖检索+联网**；Milvus **写入** resilient 不在本任务文件集（见 T12 禁止项与 Plan 接触面优先 `tools`）；AC-T3 以检索超时可结束验收。
- 单测：mock 超时/失败；断言调用经 resilient（行为上超时可结束）。

**完成标准：**
- Milvus 检索与联网路径具备超时/有界重试；单测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_rate_milvus_web_resilient.py -q
```

**禁止扩展范围：**
- 禁止削弱 Filter/user 过滤已验收行为。
- 禁止本任务改 embeddings。
- 禁止本任务改 `save_context` / 长期记忆写入架构；写入 resilient 若 Validate 对 AC-T3「写入」字面有缺口，单独开任务对齐 Plan D19，不在本任务内分叉。

---

## Task T13 — CONFIG 与 .env.example 文档化

**任务名称：** 文档化全部 RATE_/DEP_* 配置项  

**计划依据：** Plan D24；Spec AC-C1  

**依赖任务：** T01  

**允许修改的文件：**
1. `docs/CONFIG.md`
2. `代码/Multimodal_RAG/.env.example`

**实施内容：**
- 列出全部 `RATE_LIMIT_*`、`DEP_TIMEOUT_*`、`DEP_MAX_RETRIES`、`DEP_RETRY_BACKOFF_MS` 默认值与含义。
- 说明非法配置回退 + `[rate-config]`；说明背压为立即拒绝、无排队。
- 不写入真实密钥。

**完成标准：**
- 文档与 example 含上述键；可用 rg 核对。

**验证命令：**
```bash
rg -n "RATE_LIMIT_|DEP_TIMEOUT_|DEP_MAX_RETRIES|DEP_RETRY_BACKOFF" "docs/CONFIG.md" "代码/Multimodal_RAG/.env.example"
```

**禁止扩展范围：**
- 禁止写入真实 API Key。
- 禁止大改无关 CONFIG 章节语义。

---

## Task T14 — 组合验收与全量回归

**任务名称：** 补齐 AC 组合单测并跑全量 pytest  

**计划依据：** Plan §9 DoD、D23、D25；Spec §5 适用 AC（G3=N/A）  

**依赖任务：** T01–T13  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_rate_ac_combo.py`（新建或仅测）
2. `代码/Multimodal_RAG/utils/qa_entry.py`（仅纯编码修复）
3. `代码/Multimodal_RAG/utils/resilient_call.py`（仅纯编码修复）

**实施内容：**
- 组合测：过载文案无密钥；依赖耗尽用户文案；配置非法回退；双入口门禁复跑。
- 运行 `tests/test_rate*.py`、`tests/test_resilient*.py`、`tests/test_settings_rate*.py`、`tests/test_admission*.py`、`tests/test_qa_entry.py`、`tests/test_invoke_llm_resilient.py`。
- 全量 `tests/` 回归；失败仅纯编码修复；Spec/Plan 缺口停止上报。
- 实网 LLM/Milvus 冒烟**非**合入硬门禁。

**完成标准：**
- 速率/弹性相关单测与全量 pytest 全绿；AC-G3 保持文档 N/A。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_rate_resilience.py tests/test_admission_control.py tests/test_qa_entry.py tests/test_resilient_call.py tests/test_invoke_llm_resilient.py tests/test_rate_*.py -q
cd "代码/Multimodal_RAG" && python -m pytest tests/ -q
```

**禁止扩展范围：**
- 禁止借回归重构无关模块。
- 禁止把实网依赖设为硬门禁。
- 禁止实现有界排队（AC-G3）。

---

## 任务依赖图（DAG）

```
T01 ──► T02 ──────────────┐
 │                        ▼
 ├──► T07 ──► T03 ──► T04 ──┐
 │         │          │     ├──► T06 ──┐
 │         │          └► T05 ──┘       │
 │         ├──► T08 ──► T09 ───────────┼──► T14
 │         │         └► T10 ───────────┤
 │         ├──────► T11 ───────────────┤
 │         └──────► T12 ───────────────┤
 └────────────────► T13 ───────────────┘
```

（T09 另依赖 T04、T05；图中省略交叉边以免拥挤，见各任务「依赖任务」。）

---

## 与 Spec AC 映射

| Spec AC | 主要任务 |
|---------|----------|
| AC-G1 | T02、T04、T05 |
| AC-G2 | T02、T03 |
| AC-G3 | **N/A**（文档；T02 禁止排队） |
| AC-U1 | T02 |
| AC-U2 | T02 |
| AC-T1 | T07、T08、T09、T10 |
| AC-T2 | T07、T11 |
| AC-T3 | T07、T12 |
| AC-T4 | T07、T12 |
| AC-R1 | T07 |
| AC-R2 | T07 |
| AC-R3 | T03、T07、T14 |
| AC-C1 | T01、T13 |
| AC-C2 | T01、T14 |
| AC-S1 | T04、T05、T06、T09 |
| AC-P1 | T04、T06 |
| AC-P2 | T03、T14 |

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 T01–T14，对齐 Plan v1.0.1 |
| 1.0.1 | 2026-12-14 | 三项检查：T03 依赖 T07 锁死异常 import；T12 写入范围锁死不内部分叉 |
| 1.0.2 | 2026-12-14 | 对齐 Plan v1.0.2：`run_qa_guarded_async` |

---

## 三项检查记录（v1.0.1）

| # | 检查项 | 结果 |
|---|--------|------|
| 1 | 每项含计划依据、依赖任务、文件范围（允许修改的文件）、完成标准、验证命令 | **通过**（T01–T14 字段齐全） |
| 2 | 依赖为有向无环 | **通过**（见 DAG；T03→T07 后仍无环） |
| 3 | 技术方案均可追溯 Spec/Plan | **通过**（v1.0.1 消除 T03/T12 任务内软分叉；search_node∈D19 关键 sync） |

---

## Implement 记录

| 项 | 内容 |
|----|------|
| 状态 | **T01–T14 完成** |
| 证据 | 速率相关单测全绿；全量 `tests/` **216 passed**（2026-12-14） |
| Plan 修正 | v1.0.2：`run_qa_guarded_async` + Gradio `admit_or_reject`（async generator） |

---

**下一步（SDD）：** Validate（对照 Spec AC 出报告）。
