# Plan：建库 / 问答 Worker 拆分

| 项 | 内容 |
|----|------|
| 计划 ID | PLAN-WORKER-INGEST-QA-SPLIT-001 |
| 版本 | **1.0.2** |
| 状态 | **Locked**（设计决策已拍板，可拆 Tasks） |
| 日期 | 2026-12-14 |
| 对应 Spec | `docs/spec-worker-ingest-qa-split.md` **v1.1.0**（SPEC-WORKER-INGEST-QA-SPLIT-001，Clarified） |
| 宪法引用 | `docs/constitution.md` §2.4、§3、§3.6、§3.7 |
| 前置依赖 | SPEC-CFG-EXT；SPEC-SEC-JAIL-FILTER；SPEC-RATE-RESILIENCE；`main.py` ProcessorAPP 建库；`path_jail`；`safe_error_message` |
| SDD 约束 | **不修改** Spec AC；不覆盖其它 Plan；**不改**评估阈值、人审、Jail、Filter、CHK、Intent、CTX、限流阈值、Egress、Registry 语义 |
| 修订说明 | v1.0.2：D17 明确 md_dir 目录用 roots 校验、pdf 用 assert_readable_path；v1.0.1 三项验证；v1.0.0 Locked |

> **For agentic workers:** Implement via Tasks；每任务 ≤3 文件。本 Plan 已锁定决策，Tasks 不得重新打开并行可选方案。

**Goal:** 为建库提供有界作业队列与可查询状态，并与在线问答限流隔离。

**Architecture:** 进程内 `IngestJobManager`（有界队列 Q + 并发信号量 W + 单作业超时 T）；`main.py` 存库入口改为提交作业；问答入口零改语义。

**Tech Stack:** 现有 Python/`threading`；不引入 Celery/RQ；不强制独立 OS 进程（Q6）。

## Global Constraints

- 不得削弱 Jail / Filter / 入口限流 / Egress / 人审 / Intent / CTX / Registry。
- 错误与日志不回显 API 密钥与口令。
- Spec 行为优先；本 Plan 只定实现手段。

---

## 0. 已拍板决策清单（Locked Decisions）

| ID | 决策 | 来源 |
|----|------|------|
| D1 | Settings：`INGEST_MAX_RUNNING` 默认 **2**；非法/非正 → 回退 2 + `[ingest-config]` | Q1 / AC-W1 / AC-C1 |
| D2 | Settings：`INGEST_QUEUE_MAX` 默认 **8**；非法/负 → 回退 8；**0 合法**（表示不允许排队，并发满则立即拒） | Q2 / AC-W2 / B-6 |
| D3 | Settings：`INGEST_JOB_TIMEOUT_MS` 默认 **600000**；非法/非正 → 回退 600000 + `[ingest-config]` | Q3 / AC-W3 |
| D4 | 新建 **`utils/ingest_jobs.py`**：`IngestJobManager` 单例；进程内实现（Q6）；**不**引入 Celery/RQ/Redis 队列 | Q6 / Spec §8 |
| D5 | 作业状态枚举（唯一字符串）：`queued` / `running` / `succeeded` / `failed` | AC-J2 |
| D6 | API（唯一）：`submit_job(runner, *, meta=None) -> str`（返回 job_id）；`get_job(job_id) -> JobRecord`；`reset_for_tests(...)` | AC-J1 / AC-J2 / AC-I1 |
| D7 | `runner` 为 **零参可调用**；由 Manager 在 worker 线程中调用；测试可注入 Fake/慢/抛错 runner | AC-J3 / AC-J4 / AC-W* |
| D8 | 提交成功路径状态机（唯一）：创建 JobRecord(status=`queued`) → 入队 → 调度成功后改为 `running` → 结束为 `succeeded` 或 `failed`。**禁止**跳过 `queued` | Q4 / AC-J1 / BR-7 |
| D9 | 队列：内存 deque；长度 = 处于 `queued` 的作业数；当 `len(queued)==INGEST_QUEUE_MAX` 时 `submit_job` **立即抛 `IngestQueueFullError`**（`user_message`=D14 队列满文案）；调用方捕获后展示该文案 | AC-W2 / E-1 |
| D10 | 并发：`threading.BoundedSemaphore(W)`；worker 循环：取 queued → acquire → 标 running → 执行 → release；running 数 ≤ W | AC-W1 |
| D11 | 超时（唯一）：worker 内 `concurrent.futures.Future.result(timeout=INGEST_JOB_TIMEOUT_MS/1000.0)` 执行 `runner`；**不**走 `resilient_call`（避免与依赖重试语义混淆）。超时 → status=`failed`，`error_code=timeout`；日志 `[ingest-job] result=timeout id=…` | AC-W3 / E-3 |
| D12 | 执行异常：status=`failed`，`error_code=exec_error`；JobRecord **不**写入原始异常字符串；查询侧对 exec_error 展示固定文案 `建库作业执行失败。`；日志 `[ingest-job] result=failed id=…`（日志亦禁止拼密钥） | AC-J4 / AC-C2 / E-2 |
| D13 | 未知 job_id：`get_job` 抛 **`IngestJobNotFoundError`**（`user_message`=`建库作业不存在。`）；日志 `[ingest-job] result=unknown_id` | AC-J2 / E-4 |
| D14 | 用户/调用方可见固定文案（唯一）：队列满 `建库任务队列已满，请稍后再试。`；组件故障 `建库服务暂时不可用，请稍后再试。`；作业不存在 `建库作业不存在。`；执行失败 `建库作业执行失败。`；查询 `error_code` 仅机器码（`timeout`/`exec_error`），不含密钥 | AC-W2 / AC-F1 / AC-C2 / AC-J4 |
| D15 | Manager 内部异常（调度线程崩溃、存储字典异常等）→ **fail-closed**：置内部 `_fault=True`；后续 `submit_job` 抛 `IngestFaultError`（文案=D14 故障）；日志 `[ingest-job] result=fault` | Q5 / AC-F1 / E-5 |
| D16 | **强制挂载点**：`main.py` 的 `ProcessorAPP.save_to_knowledge` 将「切分+写 Milvus」包成 runner，经 `submit_job` 提交；同步返回含 job_id 的提示（**不**阻塞等作业完成）。**必须**提供模块级 **`get_ingest_job_status(job_id) -> dict`**（封装 `get_job`，映射异常为文案） | AC-J1 / AC-J2 / US-2 |
| D17 | 提交前 Jail（**不**改 `path_jail.py` 文件语义）：若 `pdf_path` 非空 → **`assert_readable_path(pdf_path)`**；对 **`md_dir` 目录** → `resolve` 后须落在 `get_allowed_read_roots()` 任一根之下（允许目录；根空 → `PathJailError("roots_empty")`，越界 → `PathJailError("outside_root")`）。捕获 `PathJailError`，**不入队**，`save_to_knowledge` **return** `e.user_message` | AC-P1 / B-2 |
| D18 | **不**修改 `utils/qa_entry.py` / AdmissionController / `workflow*` 限流挂载；建库 Manager **不**调用 `run_qa_guarded*`；源码门禁断言无旁路 | AC-I1 / AC-I2 |
| D19 | AC-I2 验证（唯一）：队列已满后调用 **`AdmissionController.try_enter(user_id)`**（真实单例可 `reset_for_tests`）——必须仍返回 ticket 或抛既有 `RateLimitedError`（限流层可响应）；**禁止**用完全 Fake 控制器冒充通过 | AC-I2 |
| D20 | job_id：`uuid4().hex`（小写十六进制字符串） | AC-J1 |
| D21 | JobRecord 字段（最小）：`job_id: str`、`status: str`、`error_code: str \| None`、`created_at: float`、`updated_at: float`；时间戳一律 **`time.time()`** | AC-J2 |
| D28 | AC-J1 验证：`submit_job` 后在调度线程抢占前，测试侧持锁或用 `reset_for_tests(auto_start=False)` **暂停调度**，断言 `get_job` 为 `queued`；再启动调度 | AC-J1 |
| D22 | 日志前缀：`[ingest-config]`（配置回退）；`[ingest-job]`（提交拒/超时/失败/未知/fault） | Spec §3.4 |
| D23 | CONFIG.md + `.env.example` 文档化 `INGEST_MAX_RUNNING` / `INGEST_QUEUE_MAX` / `INGEST_JOB_TIMEOUT_MS` | AC-C1 |
| D24 | 测试：Fake runner；慢 runner；抛错 runner；**不**要求实网 OCR/Milvus 为合入硬门禁 | DoD |
| D25 | 不改：评估 0.7、`interrupt_before`、Intent 表、Egress、`capability_registry` 默认 ID | AC-P2 |
| D26 | `save_context` 现有无界线程池**本迭代不删除**（长期记忆写路径）；本规格强制集是 **PDF→知识库建库作业**（`save_to_knowledge`）；二者隔离说明写入 CONFIG 一句即可 | Spec 范围「建库」 |
| D27 | 提交非法/空 md_dir：在 `save_to_knowledge` 入口仍先同步校验，不调用 `submit_job` | B-2 |

---

## 0.1 架构师速览（≤5 分钟）

| 项 | 一句话 |
|----|--------|
| 作业管理 | 进程内 `IngestJobManager`：queued→running→succeeded/failed |
| 上界 | W=2 并发；Q=8 队列；T=600s 超时 |
| 挂载 | `main.save_to_knowledge` → `submit_job` |
| 问答 | 不改 Admission；建库满不影响限流可响应 |
| 测试 | Fake/慢/错 runner；实网非硬门禁 |

---

## 1. 目标与非目标

### 1.1 目标

建库作业可提交、可查询；W/Q/超时有界；与问答限流隔离；配置外置；不泄密钥；不削弱 Jail/人审。

### 1.2 非目标

与 Spec §8 一致：无 K8s Job 平台、无强制 Celery、不改问答图/限流阈值/Egress/Registry。

---

## 2. 技术选型（全部已锁定）

| 决策 | 选型（终稿） | 理由 |
|------|----------------|------|
| 运行模型 | 同进程线程池/调度循环 | Q6 |
| 队列 | 内存 deque + 锁 | 可测、零新依赖 |
| 并发 | BoundedSemaphore(W) | 对齐 Rate/Egress 模式 |
| 超时 | `Future.result(timeout=…)`（D11） | 与依赖重试解耦 |
| 挂载 | `main.save_to_knowledge` + `get_ingest_job_status` | 现建库 Gradio 入口 |

**明确不引入：** Celery、RQ、Redis 队列、独立 OS Worker 进程（本迭代）。

---

## 3. 架构

### 3.1 提交与调度

```
save_to_knowledge(...)
  → path/config 校验（Jail / require_*）
  → submit_job(runner=lambda: split+milvus)
       → if fault: IngestFaultError
       → if queue full: IngestQueueFullError
       → create record status=queued; enqueue; return job_id
  → return "已提交建库作业 job_id=…"

worker loop:
  dequeue → status=running → run with timeout → succeeded|failed
```

### 3.2 错误分类（锁定）

| 类别 | 异常 / 信号 | 用户文案 |
|------|-------------|----------|
| 队列满 | `IngestQueueFullError` | `建库任务队列已满，请稍后再试。` |
| 组件故障 | `IngestFaultError` | `建库服务暂时不可用，请稍后再试。` |
| 未知作业 | `IngestJobNotFoundError` | 可区分「作业不存在」（固定短文案：`建库作业不存在。`） |
| 超时/执行失败 | status=failed + error_code | 查询：code + D14 固定文案；无密钥 |
| 作业不存在 | `IngestJobNotFoundError` | `建库作业不存在。` |

---

## 4. 配置

| 变量 | 默认 | 说明 |
|------|------|------|
| `INGEST_MAX_RUNNING` | `2` | 最大 running 作业数 W |
| `INGEST_QUEUE_MAX` | `8` | 最大 queued 深度 Q（0=不允许排队） |
| `INGEST_JOB_TIMEOUT_MS` | `600000` | 单作业超时 |

---

## 5. 代码接触面

| 路径 | 变更 |
|------|------|
| `utils/settings.py` | INGEST_* 字段与校验 |
| `utils/ingest_jobs.py` | **新建** Manager / 异常 / JobRecord |
| `main.py` | `save_to_knowledge` 改 submit；**必须**含 `get_ingest_job_status`（D16） |
| `docs/CONFIG.md` / `.env.example` | 文档 |
| `tests/test_ingest_*.py` | AC 单测与门禁 |

**不修改语义：** `qa_entry`、`admission_control`、`path_jail` 策略、`qa_graph` interrupt、Intent 表、egress。

---

## 6. 逐条验收标准覆盖

### 6.1 作业生命周期

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-J1** | `submit_job` 返回 uuid；记录先 `queued` | **单测** 暂停调度后断言 queued（D28） |
| **AC-J2** | `get_job` 四态；未知抛 `IngestJobNotFoundError` | **单测** |
| **AC-J3** | Fake runner 成功 → `succeeded` | **单测** |
| **AC-J4** | Fake runner 抛错 → `failed`/`exec_error`；展示文案无 `sk-` | **单测** |

### 6.2 上界与背压

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-W1** | Semaphore(W)；慢任务占满后新任务 queued 且 running≤W | **单测** |
| **AC-W2** | queued 达 Q 后 submit 抛 `IngestQueueFullError` | **单测** |
| **AC-W3** | 超时 → failed/`timeout` | **单测** Fake 睡眠 > T（可用短 T 注入 `reset_for_tests`） |

### 6.3 与问答隔离

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-I1** | Manager 不引用 qa_entry；问答仍用 Admission | **源码门禁** rg：`ingest_jobs` 无 `run_qa_guarded`/`admit_or_reject`；`qa_entry` 无 ingest 旁路 |
| **AC-I2** | 队列满后 `AdmissionController.try_enter` 仍可返回 ticket 或抛 `RateLimitedError`（D19） | **单测** 组合 |

### 6.4 配置与安全

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-C1** | Settings + CONFIG + `.env.example` | **单测** 非法回退；**文档 rg** |
| **AC-F1** | 注入 `_fault=True` 后 submit → `IngestFaultError` + D14 文案 | **单测** |
| **AC-C2** | 失败/拒绝文案与日志无密钥子串 | **单测** |
| **AC-P1** | 提交前 Jail；不改 path_jail 模块 | **单测** 越界不入队 + **源码门禁** |
| **AC-P2** | 不改 interrupt/Intent/egress | **源码门禁** |

### 6.5 边界 / 异常挂钩

| Spec | 挂钩 |
|------|------|
| B-1 | `get_job` 幂等读 succeeded |
| B-2 | D27 同步校验 |
| B-3 | 无观测依赖 |
| B-4 | runner 内既有 ConfigMissingError → failed |
| B-5 | 不改问答默认路径 |
| B-6 | Q=0 时并发满立即拒 |
| E-1…E-6 | D9 / D12 / D11 / D13 / D15 / D1–D3 |

---

## 7. 实施阶段（供 Tasks 拆分）

| 阶段 | 内容 | 对应 AC |
|------|------|---------|
| P1 | Settings INGEST_* | C1 |
| P2 | IngestJobManager 生命周期 + W/Q/超时 + fault | J*、W*、F1、C2 |
| P3 | main.save_to_knowledge 挂载 + Jail | J1、P1、B-2 |
| P4 | 隔离门禁 + CONFIG + 全量回归 | I1、I2、P2、DoD |

---

## 8. 风险与回滚

| 风险 | 缓解 |
|------|------|
| 同进程建库仍争用 CPU | W 默认 2；可外置下调；后续再拆 OS 进程 |
| 超时杀不掉卡死原生扩展 | 以 Future 超时标 failed；文档注明最佳努力 |
| 与 save_context 线程池叠加 | D26 范围隔离；CONFIG 说明 |

回滚：`save_to_knowledge` 临时改回同步执行（不推荐）；增大 W/Q。

---

## 9. 完成定义（DoD）

- [x] §6 每条 AC 有自动化或源码/文档门禁证据  
- [x] Fake/慢/错/超时/队列满/fault 单测绿  
- [x] 问答限流源码门禁绿；interrupt/Jail/Egress 未削弱  
- [x] CONFIG / `.env.example` 含 INGEST_*  
- [x] 全量 pytest 回归绿  
- [x] 实网 OCR/Milvus 冒烟非硬门禁（本迭代不设硬门禁）  

---

## 10. Plan 通过标准（自检）

| # | 标准 | 结果 |
|---|------|------|
| 1 | Spec 每条 AC 均有对应设计 | **通过**（§6 全表 14 条；2026-12-14 复核） |
| 2 | 无「待定」或并行可选方案 | **通过**（v1.0.1 已锁死 D9/D11/D12/D16/D17/D19/D21/D28） |
| 3 | 任意两决策无矛盾 | **通过**（超时仅 Future；查询 API 必做；Jail=pdf assert + md_dir roots；Admission 真实 try_enter） |
| 4 | 不改 Spec AC 原文 | **通过** |
| 5 | 与既有能力并存 | **通过**（D17/D18/D25/D26） |

---

## 11. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 Locked；逐条覆盖 Spec v1.1.0 AC；锁死同进程 JobManager 与 main 挂载 |
| 1.0.1 | 2026-12-14 | 三项验证：锁死超时实现、异常文案、Jail API、状态查询必做、I2 用真实 Admission、queued 断言暂停调度 |
| 1.0.2 | 2026-12-14 | Implement 发现：`assert_readable_path` 仅文件；D17 改为 pdf 文件 assert + md_dir 目录 roots 校验 |

---

**SDD 状态：** Tasks 已拆 — 见 `docs/tasks-worker-ingest-qa-split.md`（T01–T06）→ Implement → Validate。
