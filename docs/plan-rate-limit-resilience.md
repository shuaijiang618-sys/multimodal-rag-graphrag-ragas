# Plan：API 限流与背压；关键依赖超时/重试

| 项 | 内容 |
|----|------|
| 计划 ID | PLAN-RATE-RESILIENCE-001 |
| 版本 | **1.0.2** |
| 状态 | **Locked**（设计决策已拍板，可拆 Tasks） |
| 日期 | 2026-12-14 |
| 对应 Spec | `docs/spec-rate-limit-resilience.md` **v1.1.0**（SPEC-RATE-RESILIENCE-001，Clarified） |
| 宪法引用 | `docs/constitution.md` §3.1、§3.2、§3.6、§3.7 |
| 前置依赖 | SPEC-CFG-EXT；问答入口 `workflow.execute_graph` / Gradio 处理函数；`safe_error_message`；既有 Intent/CTX/CHK/Jail/Filter |
| SDD 约束 | **不修改** Spec AC；不覆盖其它 Plan；**不改**评估路由阈值、人审、Jail、Filter、Checkpointer、Intent、上下文记忆 |
| 修订说明 | v1.0.2：D12 明确 async 入口用 `run_qa_guarded_async`；v1.0.1 锁死软分叉；v1.0.0 Locked |

---

## 0. 已拍板决策清单（Locked Decisions）

| ID | 决策 | 来源 |
|----|------|------|
| D1 | Settings：`RATE_LIMIT_GLOBAL_CONCURRENCY` 默认 **8**；非法/非正 → 回退 8 + `[rate-config]` | Q1 / AC-C1 / AC-C2 |
| D2 | Settings：`RATE_LIMIT_USER_MAX` 默认 **10**；`RATE_LIMIT_USER_WINDOW_SECONDS` 默认 **60**；非法回退 + `[rate-config]` | Q2 / AC-U1 |
| D3 | Settings 超时（ms）：`DEP_TIMEOUT_LLM_MS=60000`、`DEP_TIMEOUT_EMBED_MS=30000`、`DEP_TIMEOUT_MILVUS_MS=10000`、`DEP_TIMEOUT_WEB_MS=15000`；非法/非正回退各自默认 + `[rate-config]` | Q4 / AC-T* |
| D4 | Settings：`DEP_MAX_RETRIES` 默认 **2**；非法（负/非数）回退 2；**0 合法**（表示不重试） | Q5 / AC-R1 |
| D5 | 新建 **`utils/admission_control.py`**：`AdmissionController` 单例；`try_enter(user_id) -> AdmissionTicket \| raise RateLimitedError`；`ticket.release()` 于 `finally` | AC-G1 / AC-U1 / AC-U2 |
| D6 | 全局并发：进程内 **`threading.BoundedSemaphore`**，容量=G；`acquire(blocking=False)` **非阻塞**；失败 → 立即拒绝 | Q3 / AC-G1 / BR-3 |
| D7 | 用户速率：按 **user** 的滑动窗口计数（窗口秒=D2）；第 R+1 次 `try_enter` 失败 → 立即拒绝；用户间字典隔离 | Q9 / AC-U1 / AC-U2 |
| D8 | 检查顺序（唯一）：① 校验/规范化 user（非法走既有 Filter 语义，不放宽）；② 用户速率；③ 全局并发；④ 成功发放 ticket | AC-U2 / B-3 |
| D9 | 背压用户文案（固定）：`系统繁忙，请稍后再试。`；日志 `[rate-limit] reason=user_rate|global_concurrency|controller_fault` | AC-G2 / AC-R3 / E-1 |
| D10 | 限流组件异常 → **fail-closed**：抛/返回与过载同类用户文案；日志 `[rate-limit] reason=controller_fault` | Q8 / E-7 / BR-9 |
| D11 | **不**实现有界排队；AC-G3 本迭代 **N/A** | Q3 |
| D12 | 入口挂载点（唯一共用）：新建 **`utils/qa_entry.py`**：（1）同步 `run_qa_guarded`；（2）协程返回值入口用 `run_qa_guarded_async`；（3）async generator（Gradio `submit_llm`）用同模块 `admit_or_reject(user_id) -> ticket\|str`，过载返回文案字符串，成功返回 ticket 且 `finally: ticket.release()`。三者共用同一 AdmissionController；禁止一端裸跑 | AC-S1 / AC-G1 |
| D13 | `runner` 为现有图执行逻辑；**不**删除 `interrupt_before`；ticket 在整次入口调用（含等待人审恢复的同一次入口调用）结束时释放——人审中断若占用并发名额直至该次 `execute` 返回，属本迭代接受行为（不另开长租约 API） | AC-P1 / B-6 |
| D14 | 新建 **`utils/resilient_call.py`**：`resilient_call(fn, *, timeout_ms, max_retries, dep_name, is_retryable)`；内部 `ThreadPoolExecutor` + `future.result(timeout)` 包同步 `fn`；超时 → `DependencyTimeoutError` | AC-T1…T4 / E-3 |
| D15 | 重试：仅当 `is_retryable(exc)`；额外次数 ≤ `DEP_MAX_RETRIES`；间隔 **有界固定 200ms**（可配置 `DEP_RETRY_BACKOFF_MS` 默认 200，非法回退 200）；耗尽一律抛 **`DependencyExhaustedError`**（`cause=` 最后一次异常，供日志；用户侧只用 D21 文案） | Q5 / AC-R1 / BR-5 |
| D16 | `is_retryable` 锁定规则：异常消息/属性含 **429**、HTTP **5xx**、或类型为 `DependencyTimeoutError` → True；含 **401/403/unauthorized/invalid api** 或 `FilterValidationError` / `ConfigMissingError` → False；其它默认 **False**（保守） | Q6 / AC-R2 |
| D17 | LLM 路径：在 `my_llm.py` 增加 **`invoke_llm_resilient(llm, messages)`**，内部 `resilient_call(..., timeout=DEP_TIMEOUT_LLM_MS)`；`workflow`/`workflow_gradio`/`intent_node`/`prepare_context` 中生产 LLM `invoke` 改为走该函数（测试 Fake 可绕过） | AC-T1 |
| D18 | 嵌入路径：`call_dashscope_once` / 对外嵌入入口包 `resilient_call`（`DEP_TIMEOUT_EMBED_MS`）；**删除** `embeddings_utils` 中无上限窗口 `time.sleep` 限速；429/超时仅走 D15 有界重试（退避=`DEP_RETRY_BACKOFF_MS`），禁止无限 sleep | AC-T2 / BR-3 |
| D19 | 向量库：`search_context` 内 `hybrid_search` 与关键 sync Milvus 调用包 `resilient_call`（`DEP_TIMEOUT_MILVUS_MS`）；写入路径同类 | AC-T3 |
| D20 | 联网：`my_search` / 智谱调用包 `resilient_call`（`DEP_TIMEOUT_WEB_MS`）；联网关闭则不强制 | AC-T4 / B-4 |
| D21 | 用户可见依赖失败模板固定为：`依赖服务暂时不可用，请稍后再试。`；入口捕获依赖异常后只返回该模板（可用 `safe_error_message` 兜底清洗），禁止把原始异常字符串拼进用户结果 | AC-R3 / AC-P2 / BR-6 |
| D22 | 日志前缀：`[rate-config]` / `[rate-limit]` / `[dep-timeout]` / `[dep-retry]` / `[dep-exhausted]` | §3.8 |
| D23 | 测试：内存 AdmissionController 可重置；`resilient_call` 用 Fake 慢函数/可抛异常；**不**要求实网 LLM/Milvus 为合入硬门禁 | DoD |
| D24 | CONFIG + `.env.example` 文档化全部 RATE_/DEP_* | AC-C1 |
| D25 | 不改：评估 0.7 路由、人审、Jail、Filter、CHK、Intent、CTX 记忆语义 | OoS / BR-7 |

---

## 0.1 架构师速览（≤5 分钟）

| 项 | 一句话 |
|----|--------|
| 入口 | `run_qa_guarded`：用户速率 → 全局并发 → 执行 → finally 释放 |
| 背压 | 立即拒绝固定文案；无排队 |
| 依赖 | `resilient_call` 统一超时+有界重试（429/5xx/超时） |
| 配置 | `RATE_LIMIT_*` + `DEP_TIMEOUT_*` + `DEP_MAX_RETRIES` |
| 测试 | Fake 控制器 + Fake 慢/错依赖；实网非硬门禁 |

---

## 1. 目标与非目标

### 1.1 目标

全局并发与按用户限流；立即拒绝背压；四类依赖超时与有界重试；双入口一致；配置外置；密钥不泄露。

### 1.2 非目标

与 Spec §8 一致：无 Worker 拆分、无 Egress/沙箱产品、无熔断平台、无中间件 Registry、不强制新 HTTP 框架。

---

## 2. 技术选型（全部已锁定）

| 决策 | 选型（终稿） | 理由 |
|------|----------------|------|
| 全局并发 | 非阻塞信号量 try_acquire | Q3 立即拒绝 |
| 用户速率 | 进程内滑动窗口计数 | Q2/Q9 可测 |
| 入口包装 | `run_qa_guarded` 双入口共用 | AC-S1 |
| 超时 | Future.result(timeout) 包同步调用 | 兼容现网 sync invoke |
| 重试 | 固定短退避 + 次数上限 | 有界、简单 |
| 测试 | Fake/注入 | D23 |

**明确不引入：** Redis 分布式限流（本迭代）、有界排队、自适应限流、无限 sleep 窗口。

---

## 3. 架构

### 3.1 入口

```
CLI execute_graph / Gradio handler
  → run_qa_guarded(user_id, runner)
       → admission.try_enter(user)     # D8
       → try: runner()                 # 既有 astream/图逻辑
       → finally: ticket.release()
  失败 → 返回「系统繁忙，请稍后再试。」
```

### 3.2 依赖调用

```
业务代码
  → resilient_call(fn, timeout_ms, max_retries, is_retryable)
       → 最多 1+N 次；超时/429/5xx 可重试；其它失败立即退出
  → 耗尽 → 固定降级文案 + [dep-exhausted]
```

### 3.3 错误分类（锁定）

| 类别 | 行为 |
|------|------|
| 入口限流 | 不进 runner；用户过载文案 |
| 可重试依赖错误 | 有界重试 |
| 不可重试依赖错误 | 立即降级 |
| 控制器故障 | fail-closed 过载文案 |

---

## 4. 配置

| 变量 | 默认 | 说明 |
|------|------|------|
| `RATE_LIMIT_GLOBAL_CONCURRENCY` | `8` | 全局并发 |
| `RATE_LIMIT_USER_MAX` | `10` | 窗口内每用户最大次数 |
| `RATE_LIMIT_USER_WINDOW_SECONDS` | `60` | 用户速率窗口 |
| `DEP_TIMEOUT_LLM_MS` | `60000` | LLM 超时 |
| `DEP_TIMEOUT_EMBED_MS` | `30000` | 嵌入超时 |
| `DEP_TIMEOUT_MILVUS_MS` | `10000` | 向量库超时 |
| `DEP_TIMEOUT_WEB_MS` | `15000` | 联网超时 |
| `DEP_MAX_RETRIES` | `2` | 最大额外重试次数 |
| `DEP_RETRY_BACKOFF_MS` | `200` | 重试间隔 |

---

## 5. 代码接触面

| 路径 | 变更 |
|------|------|
| `utils/settings.py` | RATE_/DEP_* 字段与校验 |
| `utils/admission_control.py` | **新建** 准入 |
| `utils/qa_entry.py` | **新建** `run_qa_guarded` |
| `utils/resilient_call.py` | **新建** 超时重试 |
| `utils/embeddings_utils.py` | 去无限 sleep；嵌 resilient |
| `my_llm.py` | `invoke_llm_resilient` |
| `graph/tools.py` | Milvus/联网包 resilient |
| `graph/workflow.py` / `workflow_gradio.py` | 入口走 guarded；LLM invoke 改包装 |
| `graph/intent_node.py` / `prepare_context_node.py` | 生产 LLM 走包装（保持 Fake 可测） |
| `docs/CONFIG.md` / `.env.example` | 文档 |
| `tests/test_rate_*.py` / `test_resilient_*.py` | AC 单测 |

---

## 6. 逐条验收标准覆盖

### 6.1 全局并发与背压

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-G1** | 信号量容量 G；第 G+1 次 try_enter 失败 | **单测** 占满后拒绝 |
| **AC-G2** | 固定文案 D9；入口返回该字符串 | **单测** 断言文案 |
| **AC-G3** | 本迭代 N/A（立即拒绝） | **文档标记 N/A** |

### 6.2 按用户限流

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-U1** | 窗口内 >MAX 拒绝 | **单测** |
| **AC-U2** | A 触限不影响 B（全局有余量时） | **单测** 双用户 |

### 6.3 依赖超时

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-T1** | `invoke_llm_resilient` + Fake 慢函数超时 | **单测** resilient_call |
| **AC-T2** | 嵌入入口 resilient；无无限 sleep | **单测** + 源码断言无裸 `time.sleep` 长等 |
| **AC-T3** | Milvus 调用 resilient | **单测** mock 超时 |
| **AC-T4** | 联网调用 resilient | **单测** mock 超时 |

### 6.4 重试与降级

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-R1** | 可重试异常调用次数 ≤1+N | **单测** 计数 |
| **AC-R2** | 401 类立即失败调用 1 次 | **单测** |
| **AC-R3** | 固定降级文案；`safe_error_message` | **单测** 无密钥子串 |

### 6.5 配置与一致性

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-C1** | CONFIG + `.env.example` | **文档 rg** |
| **AC-C2** | Settings 非法回退 + `[rate-config]` | **单测** |
| **AC-S1** | 双入口均 `run_qa_guarded`；源码门禁 | **源码单测** |

### 6.6 并存

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-P1** | 不改 `interrupt_before` | **源码断言** |
| **AC-P2** | 固定文案 + safe_error_message | **单测** caplog/文案 |

### 6.7 边界 / 异常挂钩

| Spec | 挂钩 |
|------|------|
| B-1…B-9 | D6 G=1 可测 / D7 / D8 / B-4 联网 / 短路径仍 guarded / D13 / 观测无关 / 图像同计 / 成功不重试 |
| E-1…E-7 | D9–D11 / D14–D16 / D10 fail-closed / D1–D4 回退 |

---

## 7. 实施阶段（供 Tasks 拆分）

| 阶段 | 内容 | 对应 AC |
|------|------|---------|
| P1 | Settings RATE_/DEP_* | C1, C2 |
| P2 | admission_control + 单测 | G1, G2, U1, U2, P2 |
| P3 | qa_entry + 双入口挂载 + 源码门禁 | S1, P1, G* |
| P4 | resilient_call + LLM/嵌入/Milvus/联网接入 | T1–T4, R1–R3 |
| P5 | 去掉嵌入无限 sleep；CONFIG/.env | T2, C1 |
| P6 | 组合测 + 全量回归 | DoD |

---

## 8. 风险与回滚

| 风险 | 缓解 |
|------|------|
| 人审占用并发名额 | D13 接受；可用增大 G 运维缓解 |
| sync LLM 占线程池 | resilient 用小池；超时可结束等待 |
| 嵌入 sleep 移除后触发上游 429 | 有界重试 + 耗尽降级 |
| 双入口漏挂 | 源码门禁测 |

回滚：入口绕过 guarded（不推荐）；配置增大 G/MAX。

---

## 9. 完成定义（DoD）

- [x] §6 每条适用 AC 有自动化或文档 N/A 证据（G3=N/A）— 见 `docs/VALIDATE-rate-limit-resilience.md`  
- [ ] 准入与 resilient Fake 测必绿  
- [ ] 双入口源码门禁绿；interrupt_before 仍在  
- [ ] 全量 pytest 回归绿  
- [ ] CONFIG / `.env.example` 含 RATE_/DEP_*  
- [ ] 实网依赖冒烟非硬门禁  

---

## 10. Plan 通过标准（自检）

| # | 标准 | 结果 |
|---|------|------|
| 1 | Spec 每条 AC 均有对应设计（G3 标明 N/A） | **通过**（§6；2026-12-14 人工复核） |
| 2 | 无「待定」或并行可选方案 | **通过**（v1.0.1 已锁死 D15 等软分叉） |
| 3 | 任意两决策无矛盾 | **通过**（见验证记录；D8/D13/D16 与 Spec Q/B 一致） |
| 4 | 不改 Spec AC 原文 | **通过** |
| 5 | 与既有能力并存 | **通过**（D13/D25） |

---

## 11. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 Locked；逐条覆盖 Spec v1.1.0 |
| 1.0.1 | 2026-12-14 | Plan 三项验证：锁死 D15 耗尽异常等软分叉 |
| 1.0.2 | 2026-12-14 | Implement：D12 增加 `run_qa_guarded_async`（对齐现网 async 入口） |

---

**下一步（SDD）：** 按 `docs/tasks-rate-limit-resilience.md`（T01–T14）Implement → Validate。
