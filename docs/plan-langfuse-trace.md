# Plan：Langfuse 基础 Trace（问答主路径节点 Span）

| 项 | 内容 |
|----|------|
| 计划 ID | PLAN-OBS-LANGFUSE-001 |
| 版本 | **1.1.0** |
| 状态 | **Locked**（设计决策已拍板，可拆 Tasks） |
| 日期 | 2026-03-13 |
| 对应 Spec | `docs/spec-langfuse-trace.md` **v1.1.0**（SPEC-OBS-LANGFUSE-001，Clarified） |
| 宪法引用 | `docs/constitution.md` §2.5、§4.5 |
| 前置依赖 | SPEC-CFG-EXT-001（Settings / `.env`）；问答图 `graph/workflow.py` 与 `workflow_gradio.py` |
| SDD 约束 | **不修改** Spec 功能范围与验收标准；不覆盖其它 Plan |
| 修订说明 | 相对 v1.0.0：关闭 Callback/显式包装、decorator/wrapper、检索落点、人审可选、user_id 优先级、T1 断言 API 等分叉；对齐 D13 与 NoOp |

---

## 0. 已拍板决策清单（Locked Decisions）

| ID | 决策 | 来源 |
|----|------|------|
| D1 | `ENABLE_LANGFUSE` 默认 **`false`**；`docs/CONFIG.md` 写明生产建议 `true` | Clarify Q1 |
| D2 | 观测开启但凭证缺失 / 后端认证失败 / 超时 / 不可达：**降级继续问答**；本地 `log.warning` 固定前缀 `[langfuse-degraded]`；**不**向用户回显密钥 | Clarify Q2 / BR-6 |
| D3 | 人审中断恢复：**允许新 root trace**；元数据必带同一 `session_id`（=`configurable.thread_id`）与 `user_id` | Clarify Q3 |
| D3a | `user_id` 解析优先级固定：① `configurable.user_name` → ② state/`inputs` 的 `user` → ③ 字面量 **`anonymous`** | 关分叉 |
| D4 | `evaluate_node` 执行且可得分数时：**必须**写入 `evaluation_score`（单值）；多指标时另写 `evaluation_scores`（JSON 字符串） | Clarify Q4 |
| D5 | 检索类 span：仅 `hit_count` + `hit_preview`（每条 ≤**200** 字，超出加 `…`）；禁止全文 | Clarify Q5 |
| D6 | 依赖：`requirements.txt` 增加 PyPI 包 **`langfuse`** | 选型 |
| D6a | **打点主路径唯一**：使用 `utils/langfuse_tracing.wrap_node(span_name, fn)` **显式包装**图节点；**不**使用 LangChain CallbackHandler 作为本迭代主打点手段（避免双轨） | 关分叉 |
| D7 | 新建 **`utils/langfuse_tracing.py`**：`is_langfuse_enabled()`、`get_tracer()`、`start_qa_trace` / `end_qa_trace`、`wrap_node`、`safe_span_attributes`、`NoOpTracer`；禁止业务节点手写密钥 | 架构 |
| D8 | Settings：`ENABLE_LANGFUSE`、`LANGFUSE_PUBLIC_KEY`、`LANGFUSE_SECRET_KEY`、`LANGFUSE_HOST`（默认 `https://cloud.langfuse.com`）、`LANGFUSE_TIMEOUT_MS`（默认 **2000**） | 配置 |
| D9 | `ENABLE_LANGFUSE=true` 但缺 PUBLIC/SECRET：**不**阻断问答；`get_tracer()` 返回 **NoOpTracer**（D2） | AC-S2 |
| D10 | 布尔非法 → **false**（E-4） | E-4 |
| D11 | 上报硬超时 `LANGFUSE_TIMEOUT_MS`；**零重试**；失败降级 | B-5 / E-2 |
| D12 | Span 名 = 图节点名（§3.2）；仅节点实际进入时开/关 span | AC-T3 |
| D13 | Root trace 名 **`qa_request`**。**仅当 tracer 为有效 LangfuseTracer（非 NoOp）时**对外创建一条；NoOp **不**对外 create（对齐 AC-T1「配置有效」与 D9） | AC-T1 |
| D14 | `workflow.py` 与 `workflow_gradio.py` 均调用同一 tracing API（B-6） | B-6 |
| D15 | 上报前密钥模式脱敏；禁止写入 Settings 中 `*_api_key` / `milvus_password` 值 | AC-P1 |
| D16 | 节点异常：span `status=error` + `error_summary=safe_error_message(...)`，再按原逻辑传播 | AC-P2 |
| D17 | Validate：单测 mock **必过**；真实 Cloud **非**合入硬门禁；CONFIG 附录可列人工实网勾选（非实现分叉） | DoD |
| D18 | 不改 top_k/阈值/路由/人审流程；不做建库 OCR span；不做成本看板 | OoS |
| D19 | NoOpTracer 供单测断言：无对外 `create_trace`；可记录内存事件供 S1 | 测试 |
| D20 | AC-S3：mock 下开关 true/false 业务返回与路由集合一致 | AC-S3 |
| D21 | **本迭代不**为 `human_approval` 打 span | 关分叉 |
| D22 | 上下文检索观测属性：在 **`graph/tools.py` 的 `search_context`** 成功返回前写入当前 span（`hit_count`/`hit_preview`）；知识库检索属性在 **`graph/search_node.py` 的 `retriever_node`** 内写入 | 关分叉 |
| D23 | AC-T1 单测断言 API 固定：mock recorder 的 **`traces`** 列表长度（或等价 `recorder.trace_count`）；禁止测试里再写 `create_trace`/`trace` 双名分支 | 关分叉 |
| D24 | 「模型生成」：凡实际执行的 `first_chatbot` / `second_chatbot` / `third_chatbot` / `fourth_chatbot` **各自**打同名 span（非互斥二选一）；AC-T2 判定为存在 `process_input` **且**至少存在上述生成节点之一 | AC-T2 |

---

## 1. 目标与非目标

### 1.1 目标

观测启用且 tracer 有效时：可关联 `qa_request` root trace + 主路径节点 span；关闭或 NoOp 时不阻断、不改业务语义；载荷无密钥明文、检索预览截断。

### 1.2 非目标

与 Spec §8 一致。

---

## 2. 技术选型（全部已锁定）

| 决策 | 选型（终稿） | 理由 |
|------|----------------|------|
| 观测后端 | Langfuse 官方 Python SDK | 宪法 |
| 打点方式 | **仅** `wrap_node` 显式包装（D6a） | 关双轨 |
| 配置 | Settings + env（D8） | cfg-ext |
| 测试 | Mock recorder + NoOpTracer（D17/D19/D23） | 不依赖实网 |
| 超时 | 2000ms、零重试（D11） | 降级 |

**明确不引入：** CallbackHandler 主打点、OTEL Collector 必选、第二套上报协议。

---

## 3. 架构

### 3.1 逻辑结构

```
Settings → get_tracer()
             │ ENABLE=false / 缺密钥 / init 失败 → NoOpTracer
             │ 否则 → LangfuseTracer
qa 入口
  → start_qa_trace (仅 LangfuseTracer 对外创建 qa_request)
  → 已 wrap_node 的图节点执行 → spans
  → end_qa_trace / flush(timeout) 失败 → [langfuse-degraded]，仍返回业务结果
```

### 3.2 Span 名称映射（终稿）

| Spec 逻辑阶段 | span name（图节点） | 强制 |
|---------------|---------------------|------|
| 输入处理 | `process_input` | 执行则打 |
| 上下文检索 | `search_context` | 执行则打；属性见 D22 |
| 知识库检索 | `retriever_node` | 执行则打；属性见 D22 |
| 联网搜索 | `web_search_node` | 执行则打 |
| 模型生成 | `first_chatbot` / `second_chatbot` / `third_chatbot` / `fourth_chatbot` | 各执行各打（D24） |
| 质量评估 | `evaluate_node` | 执行则打；分数 D4 |
| 人审 | `human_approval` | **不打**（D21） |

### 3.3 Trace 元数据（终稿）

| 字段 | 来源 |
|------|------|
| `user_id` | D3a |
| `session_id` | `configurable.thread_id`（缺则新生成 UUID 并写入 configurable，保证同会话可关联） |
| `tags` | 固定 `["qa"]`；若 state 有 `input_type` 则追加该值 |

### 3.4 降级

初始化/上报/flush 异常 → warning `[langfuse-degraded]` → NoOp 或跳过 flush → **继续问答**。

---

## 4. 配置项契约（增量）

| 环境变量 | 默认 | 规则 |
|----------|------|------|
| `ENABLE_LANGFUSE` | `false` | 非法 → false |
| `LANGFUSE_PUBLIC_KEY` | 空 | 启用但空 → NoOp |
| `LANGFUSE_SECRET_KEY` | 空 | 同上 |
| `LANGFUSE_HOST` | `https://cloud.langfuse.com` | 可覆盖 |
| `LANGFUSE_TIMEOUT_MS` | `2000` | 非法 → 2000 |

`.env.example` + `docs/CONFIG.md` 同步。

---

## 5. 模块改造清单（落点唯一）

| 模块 | 改造（终稿） | 覆盖 AC |
|------|--------------|---------|
| `utils/settings.py` | D8 字段 | S1/S2 |
| **新建** `utils/langfuse_tracing.py` | Tracer / NoOp / wrap_node / 脱敏 | 全部 |
| `requirements.txt` | `langfuse` | D6 |
| `graph/workflow.py` | start/end + 节点换为 wrap_node 注册 | T*/B-6 |
| `graph/workflow_gradio.py` | 同上 | T*/B-6 |
| `graph/tools.py` | `search_context` 写 hit 属性（D22） | T4 |
| `graph/search_node.py` | `retriever_node` 写 hit 属性；节点可被 wrap | T4/P2 |
| `graph/evaluate_node.py` | `evaluation_score`（D4） | T5 |
| `docs/CONFIG.md` + `.env.example` | 文档 | D1 |
| `tests/test_langfuse_tracing.py` 等 | mock 全 AC（D23） | D17 |

---

## 6. 逐条验收标准覆盖

### 6.1 Trace / Span

| Spec | 设计（终稿） | 验证（锁定） |
|------|--------------|--------------|
| **AC-T1** | 有效 LangfuseTracer 下 `start_qa_trace` → `recorder.traces` 长度 +1 | **单测**（D23） |
| **AC-T2** | `process_input` + 至少一生成节点 span，同 `trace_id` | **单测** |
| **AC-T3** | 未执行 web → recorder 无 `web_search_node`；路由未额外触发 | **单测** |
| **AC-T4** | `search_context` / `retriever_node` span + D5 属性 | **单测** |
| **AC-T5** | `evaluate_node` + `evaluation_score` | **单测** |

### 6.2 开关与降级

| Spec | 设计（终稿） | 验证（锁定） |
|------|--------------|--------------|
| **AC-S1** | false → NoOp；问答成功；`traces` 对外为空 | **单测** |
| **AC-S2** | true 缺密钥 → NoOp + `[langfuse-degraded]`；问答成功 | **单测** |
| **AC-S3** | D20 mock 对比 | **单测** |

### 6.3 安全与关联

| Spec | 设计（终稿） | 验证（锁定） |
|------|--------------|--------------|
| **AC-P1** | 假 key 注入属性 → 过滤后不在 recorder | **单测** |
| **AC-P2** | 节点抛错 → error span + 同 trace_id | **单测** |
| **AC-P3** | D3a user_id + session_id 写入 | **单测** |

### 6.4 边界与异常

| Spec | 挂钩 |
|------|------|
| B-1 | `process_input` 属性 `input_type=only_image` |
| B-2 | D3 新 trace + 同 session_id |
| B-3 | require 失败且未 start → 无强制节点 span；已 start 则 end error |
| B-4 | 每入口调用一次 start（有效 tracer 时一条） |
| B-5 | D11 |
| B-6 | D14 |
| E-1/E-2 | D2 |
| E-3 | D16 |
| E-4 | D10 |

---

## 7. 时序

```
提问 → get_tracer()
  → start_qa_trace（仅非 NoOp 对外建 qa_request）
  → wrap_node 节点执行
  → end/flush；失败降级
  → 返回业务结果
```

---

## 8. 测试与 DoD

| 层级 | 要求 |
|------|------|
| 单元 | T1–T5、S1–S3、P1–P3、降级、脱敏、截断 200、D23 |
| 文档 | CONFIG + `.env.example` |
| 回归 | 观测关时既有 pytest 仍绿 |

**DoD：** 单测 ✅ + 文档 ✅ + §11 勾选。

---

## 9. 实施分期（供 Tasks）

| 阶段 | 内容 | 退出 |
|------|------|------|
| P1 | Settings + langfuse_tracing（含 wrap_node/NoOp）+ S/P 基础测 | S1/S2/P1 |
| P2 | 双入口 start/end + 节点 wrap | T1–T4 |
| P3 | tools/search_node 属性 + evaluate 分数 | T5/D5/D22 |
| P4 | AC-S3 + CONFIG + 全 AC 回归 | DoD |

Tasks ≤3 文件/任务。

---

## 10. 风险与缓解（已选，无「或」）

| 风险 | 缓解 |
|------|------|
| SDK 阻塞 | D11 + 降级 |
| 双 workflow 漂移 | D14 共用 API |
| 隐私 | D5 + D15 |
| 实网不稳 | D17 mock 门禁 |
| 打点双轨 | D6a 仅 wrap_node |

---

## 11. Spec 验收追溯总表

| Spec ID | Plan 节 | 设计摘要 | 验证 |
|---------|---------|----------|------|
| AC-T1 | §6.1 | 有效 tracer → qa_request | 单测 D23 |
| AC-T2 | §6.1 | process_input + 生成系 span | 单测 D24 |
| AC-T3 | §6.1 | 无 web 无 web span | 单测 |
| AC-T4 | §6.1 | search/retriever + D22 | 单测 |
| AC-T5 | §6.1 | evaluate + score | 单测 |
| AC-S1 | §6.2 | NoOp | 单测 |
| AC-S2 | §6.2 | 缺密钥降级 | 单测 |
| AC-S3 | §6.2 | D20 | 单测 |
| AC-P1 | §6.3 | 脱敏 | 单测 |
| AC-P2 | §6.3 | 失败可关联 | 单测 |
| AC-P3 | §6.3 | D3a 元数据 | 单测 |
| B/E | §6.4 | 全挂钩 | 单测/审查 |

**覆盖计数：** **11/11**。

---

## 12. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-03-13 | Clarify 锁定；逐条 AC |
| 1.1.0 | 2026-03-13 | D3a/D6a/D13/D21–D24；关闭验证指出的分叉与矛盾 |

---

## 13. v1.1.0 三项自检

| # | 检查项 | 结果 |
|---|--------|------|
| 1 | Spec 每条 AC 有对应设计 | **通过**（§6 + §11） |
| 2 | 无待定/可选方案分叉 | **通过**（打点仅 wrap_node；人审不打；落点/断言 API/user_id 唯一） |
| 3 | 决策无矛盾 | **通过**（D13 仅非 NoOp 对外建 trace；与 D9 一致；生成节点并存非互斥） |

---

**下一步（SDD）：** 拆 Tasks → Implement。
