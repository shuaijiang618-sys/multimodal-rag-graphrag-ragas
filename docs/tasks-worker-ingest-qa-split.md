# Tasks：建库 / 问答 Worker 拆分

| 项 | 内容 |
|----|------|
| 任务清单 ID | TASKS-WORKER-INGEST-QA-SPLIT-001 |
| 版本 | **1.0.1** |
| 对应 Plan | `docs/plan-worker-ingest-qa-split.md` **v1.0.2（Locked）** |
| 对应 Spec | `docs/spec-worker-ingest-qa-split.md` **v1.1.0（Clarified）** |
| 约定 | 每任务 **≤3 个文件**；仅实现 Plan 已写方案；禁止改评估路由阈值/人审语义/Jail/Filter/Checkpointer/Intent/CTX/入口限流阈值/Egress/Registry；不覆盖其它 `docs/tasks*.md`；不引入 Celery/RQ/独立 OS Worker |
| 路径前缀 | 代码相对 `代码/Multimodal_RAG/`；文档相对仓库 `docs/`；`.env.example` 在包根 |

**执行顺序：** 按 Task ID 数字序；有依赖须先完成依赖。

**阶段对照：** T01 → Plan P1；T02–T03 → P2；T04 → P3；T05–T06 → P4。

---

## Task T01 — Settings INGEST_* 配置

**任务名称：** 扩展 Settings 支持建库作业并发 W、队列深度 Q、单作业超时  

**计划依据：** Plan D1–D3、D22、§4；Spec AC-C1  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/settings.py`
2. `代码/Multimodal_RAG/tests/test_settings_ingest.py`（新建）

**实施内容：**
- 新增字段与默认：`INGEST_MAX_RUNNING=2`、`INGEST_QUEUE_MAX=8`、`INGEST_JOB_TIMEOUT_MS=600000`。
- `INGEST_MAX_RUNNING` / `INGEST_JOB_TIMEOUT_MS`：非法或非正 → 回退默认 + 日志 `[ingest-config]`。
- `INGEST_QUEUE_MAX`：非法或**负** → 回退 8；**0 合法**（不允许排队）。
- 单测：默认值、合法覆盖、非法回退、`QUEUE_MAX=0` 可读取为 0。

**完成标准：**
- `get_settings()` 可读上述字段；单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_ingest.py -q
```

**禁止扩展范围：**
- 禁止实现 `ingest_jobs` / 改 `main.py`。
- 禁止改 RATE_/EGRESS_/TOOL_* 语义。

---

## Task T02 — IngestJobManager 生命周期（queued→终态）

**任务名称：** 实现进程内作业管理器：提交、必经 queued、成功/失败、查询与未知 ID  

**计划依据：** Plan D4–D8、D12–D14、D20–D21、D28；Spec AC-J1、AC-J2、AC-J3、AC-J4、AC-C2  

**依赖任务：** T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/ingest_jobs.py`（新建）
2. `代码/Multimodal_RAG/tests/test_ingest_job_lifecycle.py`（新建）

**实施内容：**
- 实现 `JobRecord`（`job_id/status/error_code/created_at/updated_at`，时间用 `time.time()`）。
- 异常：`IngestQueueFullError`、`IngestFaultError`、`IngestJobNotFoundError`（各带 `user_message` 对齐 Plan D14）。
- 固定文案常量导出（队列满/故障/不存在/执行失败）。
- `IngestJobManager` 单例：`submit_job(runner, *, meta=None) -> str`、`get_job(job_id)`、`reset_for_tests(*, auto_start=True, max_running=None, queue_max=None, timeout_ms=None)`。
- **D28**：`auto_start=False` 时提交后保持 `queued` 直至 `start_workers()`（或等价）；禁止跳过 queued。
- job_id = `uuid4().hex`；成功 → `succeeded`；runner 抛错 → `failed`/`exec_error`，**不**把原始异常写入 Record。
- **本任务可先用 W=1、大 Q、长超时的简化调度**（完整 W/Q/超时边界测留给 T03），但状态机必须正确。
- 单测：暂停调度断言 queued；成功；失败无 `sk-`；未知 id 抛错。

**完成标准：**
- 模块可 import；生命周期单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_ingest_job_lifecycle.py -q
```

**禁止扩展范围：**
- 禁止本任务改 `main.py` / Jail 挂载。
- 禁止引入 Celery/Redis。
- 禁止调用 `run_qa_guarded` / `admit_or_reject`。

---

## Task T03 — 并发 W、队列 Q、超时与 fail-closed

**任务名称：** 补齐 JobManager 的 W/Q 上界、Future 超时与故障熔断  

**计划依据：** Plan D9–D11、D15、D19 预备；Spec AC-W1、AC-W2、AC-W3、AC-F1、B-6  

**依赖任务：** T02  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/ingest_jobs.py`
2. `代码/Multimodal_RAG/tests/test_ingest_job_bounds.py`（新建）

**实施内容：**
- 从 Settings 读取 W/Q/T（`reset_for_tests` 可覆盖）。
- 队列满（`queued` 数 == Q）→ `submit_job` 抛 `IngestQueueFullError`。
- `BoundedSemaphore(W)`；running ≤ W；慢任务占满后新任务可 queued。
- 超时：`Future.result(timeout=T_ms/1000)`；超时 → `failed`/`timeout`；**不**用 `resilient_call`。
- `_fault=True` 后 submit → `IngestFaultError`；日志 `[ingest-job] result=fault|timeout|…`。
- 单测：W 上界；Q 满拒绝；`Q=0` 且 W 满立即拒；短 T 超时；fault fail-closed。

**完成标准：**
- 边界与 fault 单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_ingest_job_lifecycle.py tests/test_ingest_job_bounds.py -q
```

**禁止扩展范围：**
- 禁止改问答限流实现。
- 禁止本任务改 `main.py`。

---

## Task T04 — main.save_to_knowledge 挂载作业提交

**任务名称：** 建库入口改为 submit_job，并提供 get_ingest_job_status；提交前 Jail  

**计划依据：** Plan D16、D17、D27；Spec AC-J1、AC-J2、AC-P1、B-2  

**依赖任务：** T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/main.py`
2. `代码/Multimodal_RAG/tests/test_ingest_main_wire.py`（新建）

**实施内容：**
- `save_to_knowledge`：空 `md_dir` 仍同步返回提示，**不** `submit_job`。
- Jail（Plan D17）：`pdf_path` 非空则 `assert_readable_path`；`md_dir` 目录须在 `get_allowed_read_roots()` 下（根空/`outside_root` → `PathJailError`）；捕获后 `return e.user_message`，不入队。
- 将切分+`do_save_to_milvus` 包成零参 `runner`，`submit_job(runner)`；捕获队列满/fault → 返回对应 `user_message`。
- 成功提交：返回含 `job_id=` 的字符串；**不**阻塞等待作业完成。
- 新增 **`get_ingest_job_status(job_id) -> dict`**：成功返回 status/error_code；捕获 `IngestJobNotFoundError` 映射文案。
- 源码门禁：`save_to_knowledge` 含 `submit_job`；含 `assert_readable_path` 与 `get_allowed_read_roots`；含 `get_ingest_job_status`。
- 单测以源码门禁 +（可选）monkeypatch Manager 为主；**不**要求实网 OCR/Milvus。

**完成标准：**
- 挂载与 Jail 门禁测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_ingest_main_wire.py -q
```

**禁止扩展范围：**
- 禁止删除 `save_context` 线程池（Plan D26）。
- 禁止改 `qa_graph` / Intent / Egress。

---

## Task T05 — CONFIG 文档化 INGEST_*

**任务名称：** 在 CONFIG 与 .env.example 文档化建库作业 W/Q/超时；说明与 save_context 隔离  

**计划依据：** Plan D23、D26；Spec AC-C1  

**依赖任务：** T01  

**允许修改的文件：**
1. `docs/CONFIG.md`
2. `代码/Multimodal_RAG/.env.example`
3. `代码/Multimodal_RAG/tests/test_ingest_config_doc.py`（新建）

**实施内容：**
- CONFIG 增加 INGEST_* 表：默认 2 / 8 / 600000 及含义；注明非法回退与 `[ingest-config]`。
- 一句说明：本能力覆盖 PDF→知识库建库作业；`save_context` 长期记忆写路径不在本迭代强制改造。
- `.env.example` 增加三行占位/注释默认值。
- 文档 rg 单测：三变量名与默认数字出现在 CONFIG。

**完成标准：**
- 部署方无需读源码可知默认；文档门禁绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_ingest_config_doc.py -q
```

**禁止扩展范围：**
- 禁止新增实现档案/Celery 相关 env。
- 禁止改其它无关配置语义。

---

## Task T06 — 隔离门禁、并存与全量回归

**任务名称：** AC-I1/I2/P2 门禁 + 泄密抽检 + 全量 pytest  

**计划依据：** Plan D18、D19、D24、D25、§9 DoD；Spec AC-I1、AC-I2、AC-P2、AC-C2  

**依赖任务：** T04、T05  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_ingest_isolation_gates.py`（新建）
2. `代码/Multimodal_RAG/tests/test_ingest_coexist_gates.py`（新建）

**实施内容：**
- `test_ingest_isolation_gates.py`：
  - `ingest_jobs.py` 源码不含 `run_qa_guarded` / `admit_or_reject`；
  - 队列满后调用真实 `AdmissionController.try_enter`（可先 `reset_for_tests`）仍返回 ticket 或抛既有 `RateLimitedError`（D19）。
- `test_ingest_coexist_gates.py`：
  - `qa_graph` 仍含 `interrupt_before` + `human_approval`；
  - `path_jail.assert_readable_path` 仍存在；egress `run_tool` / Intent `route_by_intent` 未被本迭代删除。
- 跑全量 pytest；失败仅在本清单已允许文件内修复，否则停并上报。

**完成标准：**
- 隔离/并存门禁绿；全量 pytest 绿；DoD 可勾。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_ingest_isolation_gates.py tests/test_ingest_coexist_gates.py -q && python -m pytest -q
```

**禁止扩展范围：**
- 禁止把实网 OCR/Milvus 冒烟设为硬门禁。
- 禁止削弱 Jail/限流/人审/Egress。
- 禁止无关重构。

---

## 任务总表

| Task | 名称摘要 | 依赖 | 主 AC |
|------|----------|------|-------|
| T01 | Settings INGEST_* | — | C1 |
| T02 | Job 生命周期 | T01 | J1–J4、C2 |
| T03 | W/Q/超时/fault | T02 | W1–W3、F1 |
| T04 | main 挂载 + Jail | T03 | J1–J2、P1 |
| T05 | CONFIG 文档 | T01 | C1 |
| T06 | 隔离 + 全量回归 | T04、T05 | I1–I2、P2、DoD |

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版；按 Plan v1.0.1 P1–P4 拆 T01–T06；每任务 ≤3 文件 |
| 1.0.1 | 2026-12-14 | 对齐 Plan D17：md_dir 目录 roots / pdf assert_readable_path |

---

**SDD 状态：** T01–T06 已 Implement；Validate 见 `docs/VALIDATE-worker-ingest-qa-split.md`（Pass / 295 pytest）。
