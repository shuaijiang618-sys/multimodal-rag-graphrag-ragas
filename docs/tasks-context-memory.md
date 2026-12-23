# Tasks：上下文滑动窗口 + 摘要；长期记忆 TTL/去重

| 项 | 内容 |
|----|------|
| 任务清单 ID | TASKS-CTX-MEMORY-001 |
| 版本 | 1.0.1 |
| 对应 Plan | `docs/plan-context-memory.md` **v1.0.1（Locked）** |
| 对应 Spec | `docs/spec-context-memory.md` **v1.1.0（Clarified）** |
| 约定 | 每任务 ≤3 个文件；仅实现 Plan 已写方案；禁止改评估路由阈值/人审/Jail/Filter 安全构造/Checkpointer/Intent 路由表/top_k；不覆盖其它 `docs/tasks*.md` |
| 路径前缀 | 代码相对 `代码/Multimodal_RAG/`；文档相对仓库 `docs/`；`.env.example` 在包根 |

**执行顺序：** 按 Task ID 数字序；有依赖须先完成依赖。

**阶段对照：** T01–T02 → Plan P1；T03–T05 → P2；T06–T07 → P3；T08–T09 → P4；T10 → P5；T11–T12 → P6。

---

## Task T01 — Settings CTX_* 配置

**任务名称：** 扩展 Settings 支持上下文窗口、摘要与长期记忆参数  

**计划依据：** Plan D1–D6、§4；Spec AC-W3、AC-L3、AC-C1、AC-P1  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/settings.py`
2. `代码/Multimodal_RAG/tests/test_settings_ctx_memory.py`（新建）

**实施内容：**
- 新增字段与默认：`CTX_WINDOW_TURNS=10`、`CTX_SUMMARY_MAX_CHARS=2000`、`CTX_SUMMARY_TIMEOUT_MS=8000`、`CTX_MEMORY_TTL_SECONDS=2592000`、`CTX_MEMORY_MIN_SCORE=0.7`、`CTX_MEMORY_WRITE_WITHOUT_SCORE=false`。
- 非法/非正/越界：回退默认 + `logging.warning` 前缀 `[ctx-config]`（门槛越界指 ∉[0,1]）。
- 单测：默认、合法覆盖、非法回退。

**完成标准：**
- `get_settings()` 可读上述字段；单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_ctx_memory.py -q
```

**禁止扩展范围：**
- 禁止实现 prepare_context / 长期记忆门面。
- 禁止改 INTENT_* / CHECKPOINT_* / LANGFUSE_* 语义。

---

## Task T02 — context_budget 纯函数

**任务名称：** 实现轮次切分、窗口打包与记忆正文规范化  

**计划依据：** Plan D7、D8、D14、D22；Spec AC-W1、AC-W2、AC-D1  

**依赖任务：** T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/context_budget.py`（新建）
2. `代码/Multimodal_RAG/tests/test_context_budget.py`（新建）

**实施内容：**
- `iter_turns(messages)`：按 Human 起始切轮（含其间 Tool/AI）。
- `split_window(messages, n)` → `(overflow, recent)`。
- `pack_short_context(messages, summary, n)`：若 `summary` 非空则前置 SystemMessage（前缀「会话摘要：」），再接最近 ≤N 轮（Plan §3.2）。
- `normalize_memory_text(text)`：strip + 合并连续空白。
- `truncate_summary(text, max_chars)`：实现 Plan D14 截断（超长截断加 `…`）。
- 单测：超额不全量；窗口内完整有序；normalize 相等；截断。

**完成标准：**
- 纯函数可 import；单测全绿；无 LLM 调用。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_context_budget.py -q
```

**禁止扩展范围：**
- 禁止改 workflow / Milvus。
- 禁止引入精确 token 计数库作为本任务必选项。

---

## Task T03 — 状态字段扩展

**任务名称：** 为 MultiModalRAGState 增加摘要与记忆门禁字段  

**计划依据：** Plan D9、D19；Spec AC-S1、AC-Q2  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/my_state.py`
2. `代码/Multimodal_RAG/tests/test_ctx_state_fields.py`（新建）

**实施内容：**
- 增加：`session_summary: Optional[str]`、`ctx_budget_applied: Optional[bool]`、`skip_long_term_memory: Optional[bool]`。
- 单测：字段可赋值 / 注解存在。

**完成标准：**
- 字段存在且可赋值；单测通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_ctx_state_fields.py -q
```

**禁止扩展范围：**
- 禁止改评估/人审字段默认语义。
- 禁止在本任务改图拓扑。

---

## Task T04 — prepare_context_node 与 Fake 摘要器

**任务名称：** 实现准备节点：超额摘要并裁剪 messages  

**计划依据：** Plan D10–D15、D12、D13；Spec AC-W1、AC-W2、AC-S1、AC-S2、AC-S3  

**依赖任务：** T01、T02、T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/prepare_context_node.py`（新建）
2. `代码/Multimodal_RAG/tests/test_prepare_context_node.py`（新建）

**实施内容：**
- 协议 `ContextSummarizer`；`FakeContextSummarizer`；`LlmContextSummarizer`（超时 D3）；模块级注入钩子。
- `prepare_context_node`：轮次 ≤N → 不调用摘要器，`ctx_budget_applied=True`，messages 保持（仍 ≤N）；超额 → 摘要 overflow，写 `session_summary`，messages 替换为 pack 结果；失败 → D13 + `[ctx-summary-degraded]`。
- 成功裁剪后 `ctx_budget_applied=True`；`set_span_attributes` 可含 window/summary 标志（观测关 NoOp）。
- 单测：超额有摘要；再次超额仍有界；Fake 抛错有界+caplog；≤N 不调摘要器。

**完成标准：**
- `tests/test_prepare_context_node.py` 全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_prepare_context_node.py -q
```

**禁止扩展范围：**
- 禁止改 workflow 边（T06/T07）。
- 禁止实网 LLM 作为通过条件。

---

## Task T05 — 短路径置位 skip_long_term_memory

**任务名称：** 四短路径回复节点写入跳过长期记忆标志  

**计划依据：** Plan D19；Spec AC-Q2  

**依赖任务：** T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/intent_reply_nodes.py`
2. `代码/Multimodal_RAG/tests/test_intent_reply_nodes.py`

**实施内容：**
- `chitchat_node` / `clarify_node` / `refuse_node` / `web_disabled_node` 返回字典增加 `skip_long_term_memory: True`。
- 单测：四节点均置位；既有文案断言仍通过。

**完成标准：**
- 四节点返回含 `skip_long_term_memory is True`；相关测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_intent_reply_nodes.py -q
```

**禁止扩展范围：**
- 禁止改拒答/澄清固定文案语义。
- 禁止在本任务实现 write_long_term。

---

## Task T06 — CLI workflow 挂载 prepare_context

**任务名称：** 在 workflow.py 接入 prepare_context_node  

**计划依据：** Plan D16、D17；Spec AC-I2、AC-W1  

**依赖任务：** T04  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow.py`

**实施内容：**
- `add_node("prepare_context", wrap_node(...))`。
- 边改为：`process_input → prepare_context → intent_node`（替换原 `process_input → intent_node` 直连）。
- 保持 `interrupt_before`、intent 路由、checkpointer 不变。

**完成标准：**
- 源码可见 `prepare_context` 与边顺序；`interrupt_before` 仍在。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && rg -n "prepare_context|intent_node|interrupt_before" graph/workflow.py
```

**禁止扩展范围：**
- 禁止本任务改 `workflow_gradio.py`。
- 禁止改评估/人审阈值。

---

## Task T07 — Gradio workflow 对齐挂载

**任务名称：** 在 workflow_gradio.py 同步 prepare_context  

**计划依据：** Plan D16；Spec AC-I2  

**依赖任务：** T06  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow_gradio.py`

**实施内容：**
- 与 T06 相同节点名、边、wrap；共用 `prepare_context_node`，禁止第二套裁剪逻辑。

**完成标准：**
- 源码含同等符号与边顺序。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && rg -n "prepare_context|intent_node|interrupt_before" graph/workflow_gradio.py
```

**禁止扩展范围：**
- 禁止大改 Gradio UI / Jail 上传。

---

## Task T08 — long_term_memory 门面与 Fake 存储

**任务名称：** 实现写入门禁、去重、TTL cutoff 与 Fake 存储  

**计划依据：** Plan D18–D22、D24、D26；Spec AC-L1、AC-L2、AC-L3、AC-D1、AC-Q1、AC-Q2、AC-I1  

**依赖任务：** T01、T02、T05  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/long_term_memory.py`（新建）
2. `代码/Multimodal_RAG/tests/test_long_term_memory.py`（新建）

**实施内容：**
- `should_write_long_term(state, settings) -> (bool, reason)`：按 D19 顺序。
- `build_context_time_filter(now_ms, ttl_seconds) -> str` 时间下界片段；与 user filter 组合的助手函数（不改 `build_user_eq_filter` 内部）。
- `FakeLongTermMemory`：insert/list/search_with_ttl/dedup_refresh；`write_long_term` 可注入 Fake。
- 去重命中：不增行 + 刷新 timestamp（D22）；失败 skip + 日志。
- 单测：L1/L2/L3、D1、Q1、Q2、I1、写失败不抛给调用方（或捕获后 degraded）。

**完成标准：**
- 本文件测试全绿；无实 Milvus 依赖。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_long_term_memory.py -q
```

**禁止扩展范围：**
- 禁止本任务改 workflow 写入口（T10）。
- 禁止改 Filter 安全构造器实现。

---

## Task T09 — search_context TTL 与 save_context 底层

**任务名称：** 检索加 TTL 过滤；底层 insert 支持 message_type 会话编码  

**计划依据：** Plan D20、D21、D23；Spec AC-L1、AC-L2、AC-I1  

**依赖任务：** T08  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/tools.py`
2. `代码/Multimodal_RAG/graph/save_context.py`
3. `代码/Multimodal_RAG/tests/test_search_context_ttl.py`（新建）

**实施内容：**
- `search_context`：在 user filter 上 AND TTL 时间下界（整型毫秒）；读失败降级为空/可区分日志，不串用户。
- `async_insert` / 数据：`message_type` 支持 `AIMessage|{session_id}`；timestamp 毫秒。
- 单测：TTL 表达式含 cutoff；user filter 仍存在；可用 mock client 测组合（不强制实库）。

**完成标准：**
- TTL 相关单测绿；既有 filter 安全测不破。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_search_context_ttl.py tests/test_search_context_filter.py -q
```

**禁止扩展范围：**
- 禁止削弱 `build_user_eq_filter`。
- 禁止改 top_k 业务含义以外的检索策略大重构。

---

## Task T10 — 双入口写路径统一与源码门禁

**任务名称：** CLI/Gradio 改为 write_long_term；断言无裸 async_insert 绕门禁  

**计划依据：** Plan D25、D16；Spec AC-I2、AC-Q2  

**依赖任务：** T06、T07、T08、T09  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow.py`
2. `代码/Multimodal_RAG/graph/workflow_gradio.py`
3. `代码/Multimodal_RAG/tests/test_ctx_dual_entry_source.py`（新建）

**实施内容：**
- 成功结束写记忆处改为 `write_long_term(...)`（传入 state 分数/skip 标志/user/session/正文）。
- 源码门禁：两文件均含 `prepare_context`、`write_long_term`；断言**不存在**业务调用 `get_milvus_writer().async_insert`（允许 import `get_milvus_writer` 仅若已删除；推荐写路径只出现 `write_long_term`）。
- 保留 `interrupt_before`。

**完成标准：**
- 源码断言测试通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_ctx_dual_entry_source.py -q
```

**禁止扩展范围：**
- 禁止大改 Gradio 交互流程。
- 禁止删除人审中断点。

---

## Task T11 — CONFIG 与 .env.example

**任务名称：** 文档化 CTX_* 参数与行为摘要  

**计划依据：** Plan D27；Spec AC-C1  

**依赖任务：** T01  

**允许修改的文件：**
1. `docs/CONFIG.md`
2. `代码/Multimodal_RAG/.env.example`

**实施内容：**
- CONFIG 增加上下文/长期记忆节：窗口、摘要上限/超时、TTL、写入门槛、无评估不写；说明短路径不写、TTL 过滤、规范化去重。
- `.env.example` 增加全部 `CTX_*` 占位。

**完成标准：**
- rg 可检索到 CTX_ 与关键说明。

**验证命令：**
```bash
rg -n "CTX_|滑动窗口|TTL|0\\.7" docs/CONFIG.md
rg -n "CTX_" "代码/Multimodal_RAG/.env.example"
```

**禁止扩展范围：**
- 禁止写入真实密钥。
- 禁止大改无关 CONFIG 章节语义。

---

## Task T12 — AC 组合测与全量回归

**任务名称：** 组合覆盖主 AC 并跑全量 pytest  

**计划依据：** Plan §8–§9、D26；Spec 全 AC  

**依赖任务：** T01–T11  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_ctx_ac_combo.py`（新建）
2. `代码/Multimodal_RAG/graph/prepare_context_node.py`（仅纯编码修复）
3. `代码/Multimodal_RAG/utils/long_term_memory.py`（仅纯编码修复）

**实施内容：**
- 组合断言：W1/W2/S1/S3、L2/D1/Q1/Q2、P1 等 Fake 路径。
- 跑 `tests/test_settings_ctx_memory.py`、`tests/test_context_budget.py`、`tests/test_ctx_*.py`、`tests/test_prepare_context_node.py`、`tests/test_long_term_memory.py`、`tests/test_search_context_ttl.py`。
- 全量 `tests/`；失败仅纯编码修复；Spec/Plan 缺口停止上报。

**完成标准：**
- 上下文相关子集与全量 pytest 全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_ctx_memory.py tests/test_context_budget.py tests/test_ctx_*.py tests/test_prepare_context_node.py tests/test_long_term_memory.py tests/test_search_context_ttl.py -q
cd "代码/Multimodal_RAG" && python -m pytest tests/ -q
```

**禁止扩展范围：**
- 禁止借回归重构无关模块。
- 禁止把实 LLM/实 Milvus 设为合入硬门禁。

---

## 任务依赖图（DAG）

```
T01 ──┬──► T02 ──► T04 ──► T06 ──► T07 ──┐
      │         ▲                        │
      │         └── T03 ──► T05 ──► T08 ─┼──► T09 ──► T10 ──┐
      │                                  │                  ├──► T12
      └──────────────────────────────────┴──► T11 ──────────┘
```

---

## 与 Spec AC 映射

| Spec AC | 主要任务 |
|---------|----------|
| AC-W1 | T02、T04、T06 |
| AC-W2 | T02、T04 |
| AC-W3 | T01 |
| AC-S1 | T04 |
| AC-S2 | T04 |
| AC-S3 | T04 |
| AC-L1 | T08、T09 |
| AC-L2 | T08、T09 |
| AC-L3 | T01、T08 |
| AC-D1 | T02、T08 |
| AC-Q1 | T08 |
| AC-Q2 | T05、T08、T10 |
| AC-I1 | T08、T09 |
| AC-I2 | T06、T07、T10 |
| AC-C1 | T01、T11 |
| AC-P1 | T01 |

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 T01–T12，对齐 Plan v1.0.1 |
| 1.0.1 | 2026-12-14 | 三项检查；对齐 Plan D9 含 skip 字段；收紧 T02/T10 表述 |

---

## 三项检查记录（v1.0.1）

| # | 检查项 | 结果 |
|---|--------|------|
| 1 | 每项含计划依据、依赖、文件范围、完成标准、验证命令 | **通过**（T01–T12；文件范围=`允许修改的文件`） |
| 2 | 依赖为有向无环 | **通过**（见 DAG；无环） |
| 3 | 技术方案均可追溯 Spec/Plan | **通过**（v1.0.1：Plan D9 补 `skip_long_term_memory`；T02 pack 条件与 §3.2 一致） |

## Implement 记录

| 项 | 内容 |
|----|------|
| 状态 | **T01–T12 完成** |
| 回归 | 上下文相关子集绿；全量 `tests/` **182 passed** |
| 问题分类 | 纯编码：`MessagesState` 需 `RemoveMessage(REMOVE_ALL_MESSAGES)` 才能真正裁剪；`test_search_context_filter` 断言改为含 TTL |
| 回退 Spec/Plan/Tasks | 无（RemoveMessage 为实现层细节，符合 Plan D11 有界持久化） |

**Validate：** `docs/VALIDATE-REPORT-CTX-MEMORY.md` → **Conditional Pass**；建议合入。