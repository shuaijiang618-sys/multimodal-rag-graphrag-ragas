# Tasks：Intent 节点 + 意图路由表

| 项 | 内容 |
|----|------|
| 任务清单 ID | TASKS-INTENT-ROUTE-001 |
| 版本 | 1.0.1 |
| 对应 Plan | `docs/plan-intent-routing.md` **v1.1.0（Locked）** |
| 对应 Spec | `docs/spec-intent-routing.md` **v1.1.0（Clarified）** |
| 约定 | 每任务 ≤3 个文件；仅实现 Plan 已写方案；禁止改评估阈值/人审语义/Jail/Filter/Checkpointer/top_k；不覆盖其它 `docs/tasks*.md` |
| 路径前缀 | 代码相对 `代码/Multimodal_RAG/`；文档相对仓库 `docs/`；`.env.example` 在包根 |

**执行顺序：** 按 Task ID 数字序；有依赖须先完成依赖。

**阶段对照：** T01–T04 → Plan P1；T05–T06 → P2；T07–T09 → P3；T10–T12 → P4。

---

## Task T01 — Settings 意图阈值与超时

**任务名称：** 扩展 Settings 支持意图置信阈值与分类超时  

**计划依据：** Plan D1、D11、§4；Spec AC-S2、E-3  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/settings.py`
2. `代码/Multimodal_RAG/tests/test_settings_intent.py`（新建）

**实施内容：**
- 新增 `intent_confidence_threshold`（`INTENT_CONFIDENCE_THRESHOLD`，默认 `0.65`）、`intent_timeout_ms`（`INTENT_TIMEOUT_MS`，默认 `5000`）。
- 非法/越界/非正：回退默认；阈值回退时 `log.warning` 前缀 `[intent-config]`（可在 validator 或 get 时记录一次）。
- 单测：默认值；合法覆盖；非法回退。

**完成标准：**
- `get_settings()` 可读上述字段；单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_intent.py -q
```

**禁止扩展范围：**
- 禁止实现 intent_node 或改 workflow。
- 禁止改其它无关配置语义。

---

## Task T02 — 状态字段扩展

**任务名称：** 为 MultiModalRAGState 增加意图相关字段  

**计划依据：** Plan D2  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/my_state.py`
2. `代码/Multimodal_RAG/tests/test_intent_state_fields.py`（新建）

**实施内容：**
- 增加可选字段：`intent`、`intent_confidence`、`intent_slots`、`intent_routed`（类型与 Plan D2 一致）。
- 单测：可构造带这些字段的 state dict / 模型实例（按现有 TypedDict/类风格）。

**完成标准：**
- 字段存在且可赋值；单测通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_intent_state_fields.py -q
```

**禁止扩展范围：**
- 禁止改评估/人审相关字段默认语义。
- 禁止在本任务改路由图。

---

## Task T03 — 显式意图路由表

**任务名称：** 新建 INTENT_ROUTE_TABLE 常量模块  

**计划依据：** Plan D3、D4、§3.3；Spec AC-R7  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/intent_route_table.py`（新建）
2. `代码/Multimodal_RAG/tests/test_intent_route_table.py`（新建）

**实施内容：**
- 定义 `INTENT_ROUTE_TABLE`：`chitchat→chitchat_node`、`kb_qa→first_chatbot`、`image_search→retriever_node`、`clarify→clarify_node`、`refuse→refuse_node`、`web_fallback→web_fallback`（哨兵）。
- 单测：键集合完整；各映射值正确。

**完成标准：**
- 可 `from graph.intent_route_table import INTENT_ROUTE_TABLE`；单测通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_intent_route_table.py -q
```

**禁止扩展范围：**
- 禁止在本文件实现 LLM 分类。
- 禁止把 web 哨兵展开成两个物理节点写进表。

---

## Task T04 — normalize 与 route_by_intent 纯函数

**任务名称：** 实现意图规范化与路由函数（可单测、无 LLM）  

**计划依据：** Plan D5、D6、D7、D12、D15、D20；Spec AC-I3、AC-R2、AC-R5、AC-R8、AC-P2  

**依赖任务：** T01、T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/all_router.py`
2. `代码/Multimodal_RAG/tests/test_intent_route_by_intent.py`（新建）

**实施内容：**
- 实现 `normalize_intent(intent: str) -> str`（`multi_hop`→`kb_qa`，`ops_ingest`→`refuse`，未知→`clarify`）（Plan D5）。
- 实现 **`resolve_routed_intent(intent, confidence, threshold) -> str`**：先 normalize；若 `confidence < threshold` 返回 `clarify`；否则返回规范化意图（Plan D6/D7）。
- 实现 `route_by_intent(state) -> str`：用 `resolve_routed_intent` 得路由意图；若为 `web_fallback` 则按 `enable_web_search` 返回 `fourth_chatbot` 或 `web_disabled_node`（D12）；否则 `INTENT_ROUTE_TABLE[routed]`。
- **`intent_routed` 写入归属锁定（D6）：** 仅由 T05 `intent_node` 调用 `resolve_routed_intent` 后写入 state；`route_by_intent` **只返回节点名**、不写 state。
- 单测覆盖：R8/I3/R5/P2。
- 保留文件中既有 `route_*` 函数；主分流将在 T07 改边。

**完成标准：**
- 相关单测全绿（低置信→clarify_node；multi_hop→first_chatbot；web 开关两分支；unknown→clarify_node）。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_intent_route_by_intent.py -q
```

**禁止扩展范围：**
- 禁止本任务修改 workflow 边。
- 禁止改评估阈值路由函数语义（`route_human_node` 等）。

---

## Task T05 — intent_node 与 Fake/LLM 分类器

**任务名称：** 实现 intent_node、IntentClassifier、仅图像短接与失败降级  

**计划依据：** Plan D8、D9、D10、D18、D20；Spec AC-I1、AC-I2、AC-P1、AC-R6  

**依赖任务：** T01、T02、T04  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/intent_node.py`（新建）
2. `代码/Multimodal_RAG/tests/test_intent_node.py`（新建）

**实施内容：**
- 定义 `IntentResult`、`IntentClassifier` 协议、`FakeIntentClassifier`、`LlmIntentClassifier`（有图→multimodal，否则 llm；JSON 解析；超时用 Settings）。
- `intent_node`：`only_image` → `image_search@1.0`；否则调分类器；失败 → clarify@0 + `[intent-degraded]`；normalize；写入 `intent`/`intent_confidence`/`intent_slots`；按阈值写 `intent_routed`。
- 支持模块级/参数注入 Fake（测试用）。
- 单测：短接；Fake 成功写状态；Fake 抛错 → clarify + caplog；列表取最高置信（若实现）。

**完成标准：**
- `tests/test_intent_node.py` 全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_intent_node.py -q
```

**禁止扩展范围：**
- 禁止改 workflow 拓扑（T07）。
- 禁止实网 LLM 作为本任务通过条件。

---

## Task T06 — 短路径回复节点

**任务名称：** 实现 chitchat/clarify/refuse/web_disabled 节点  

**计划依据：** Plan D13、D24、D25、D26；Spec AC-R1、AC-R3、AC-R4、AC-R5  

**依赖任务：** T02  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/intent_reply_nodes.py`（新建）
2. `代码/Multimodal_RAG/tests/test_intent_reply_nodes.py`（新建）

**实施内容：**
- `chitchat_node`：**固定短答模板** `您好！我在这儿，有什么可以帮您的吗？`（无 LLM、无检索；对齐 Plan 短路径、便于单测）；写入 messages。
- `clarify_node`：模板以 `？` 结尾（D25）；可将 `intent_slots` 说明嵌入问句。
- `refuse_node`：固定全文 `很抱歉，该请求无法处理或不予执行。`（D24）。
- `web_disabled_node`：文案含 `联网未启用`（D26）。
- 单测：断言文案与无检索工具调用（mock）。

**完成标准：**
- 四节点可 import；单测通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_intent_reply_nodes.py -q
```

**禁止扩展范围：**
- 禁止进入 evaluate/human。
- 禁止实现 GraphRAG。

---

## Task T07 — CLI workflow 接线

**任务名称：** 在 workflow.py 挂载 intent 拓扑并削弱强制检索 Prompt  

**计划依据：** Plan D14、D16、D17、D18、D19；Spec AC-I1、AC-R1、AC-R2、AC-S1  

**依赖任务：** T03、T04、T05、T06  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow.py`

**实施内容：**
- `START→process_input→intent_node→route_by_intent`；注册短路径节点与既有节点；**删除** `process_input` 上 `route_only_image` 直连主分流。
- `kb_qa`/`image_search` 接既有后续边；短路径→END；`web_fallback` 展开目标已由 route 返回。
- `wrap_node` 包装 `intent_node` 与四个回复节点；属性含 intent（可得时）。
- 修改 `first_chatbot` Prompt：去掉「必须调用 search_context」唯一路由话术（D16）。
- 保持 `interrupt_before=['human_approval']`、checkpointer 等既有能力。

**完成标准：**
- 源码可见 `intent_node`、`route_by_intent`、四回复节点；无 `route_only_image` 作为 process_input 后主分流；`interrupt_before` 仍在。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && rg -n "intent_node|route_by_intent|chitchat_node|route_only_image|interrupt_before" graph/workflow.py
```

**禁止扩展范围：**
- 禁止本任务改 `workflow_gradio.py`。
- 禁止改评估阈值与人审文案业务含义。

---

## Task T08 — Gradio workflow 对齐接线

**任务名称：** 在 workflow_gradio.py 同步意图拓扑与 Prompt  

**计划依据：** Plan D19、AC-S1  

**依赖任务：** T07  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow_gradio.py`

**实施内容：**
- 与 T07 相同的节点集合、边、wrap、`first_chatbot` Prompt 调整。
- 共用 `intent_node` / reply / route，禁止复制第二套分类逻辑。

**完成标准：**
- 源码含同等符号；无旧 `route_only_image` 主分流。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && rg -n "intent_node|route_by_intent|chitchat_node|route_only_image|interrupt_before" graph/workflow_gradio.py
```

**禁止扩展范围：**
- 禁止大改 Gradio UI。
- 禁止改 Jail 上传逻辑。

---

## Task T09 — 双入口源码门禁

**任务名称：** 断言 CLI/Gradio 意图接线一致  

**计划依据：** Plan D19；Spec AC-S1  

**依赖任务：** T07、T08  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_intent_dual_entry_source.py`（新建）

**实施内容：**
- 两文件均含：`intent_node`、`route_by_intent`、`chitchat_node`、`clarify_node`、`refuse_node`、`web_disabled_node`。
- 均不得再以 `route_only_image` 作为 `process_input` 后的主条件边（允许函数定义残留则断言 `add_conditional_edges('process_input', route_only_image` 不存在）。
- 均保留 `interrupt_before` + `human_approval`。

**完成标准：**
- 源码断言测试通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_intent_dual_entry_source.py -q
```

**禁止扩展范围：**
- 禁止本任务改业务实现（失败回 T07/T08）。

---

## Task T10 — 意图 AC 组合单测

**任务名称：** Fake 覆盖 I/R/P 主验收路径  

**计划依据：** Plan §6、§8、D21；Spec AC-I*、AC-R*、AC-P*  

**依赖任务：** T04、T05、T06  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_intent_ac_combo.py`（新建）
2. `代码/Multimodal_RAG/graph/intent_node.py`（仅测试注入钩子，禁止改 Spec 语义）

**实施内容：**
- 组合断言：I1/I2 状态；I3 低置信；R1–R6、R8 路由目标；P1/P2；必要时用最小 StateGraph + Fake 跑通短路径消息。
- 不依赖实 LLM。

**完成标准：**
- 本文件测试全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_intent_ac_combo.py -q
```

**禁止扩展范围：**
- 禁止实网 LLM 门禁。
- 禁止改评估阈值。

---

## Task T11 — CONFIG 与 .env.example

**任务名称：** 文档化意图阈值、超时与路由表  

**计划依据：** Plan D22；Spec AC-S2、AC-R7  

**依赖任务：** T01、T03  

**允许修改的文件：**
1. `docs/CONFIG.md`
2. `代码/Multimodal_RAG/.env.example`

**实施内容：**
- CONFIG 增加 Intent 节：阈值、超时、In-Scope 意图列表与下游摘要；说明低置信澄清、仅图像短接、web 关提示。
- `.env.example` 增加 `INTENT_CONFIDENCE_THRESHOLD`、`INTENT_TIMEOUT_MS` 占位。

**完成标准：**
- 文档可检索到意图配置与路由说明；example 含变量。

**验证命令：**
```bash
rg -n "INTENT_|意图|联网未启用|0\\.65" docs/CONFIG.md
rg -n "INTENT_" "代码/Multimodal_RAG/.env.example"
```

**禁止扩展范围：**
- 禁止写入真实密钥。
- 禁止大改其它无关 CONFIG 章节语义。

---

## Task T12 — 全量回归

**任务名称：** 跑通意图相关单测与全量 pytest  

**计划依据：** Plan §8 DoD、D21、D23  

**依赖任务：** T01–T11  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_intent_ac_combo.py`（仅修测）
2. `代码/Multimodal_RAG/graph/intent_node.py`（仅纯编码修复）
3. `代码/Multimodal_RAG/graph/all_router.py`（仅纯编码修复）

**实施内容：**
- 运行所有 `tests/test_intent*.py`、`test_settings_intent.py`。
- 运行全量 `tests/`，确保既有 jail/filter/langfuse/checkpointer 仍绿。
- 失败按纯编码修复；Spec/Plan 缺口则停止上报。

**完成标准：**
- 意图子集与全量 pytest 全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_intent.py tests/test_intent_*.py -q
cd "代码/Multimodal_RAG" && python -m pytest tests/ -q
```

**禁止扩展范围：**
- 禁止借回归重构无关模块。
- 禁止把实 LLM 设为合入硬门禁。

---

## 任务依赖图（DAG）

```
T01 ──┬──► T04 ──► T05 ──┐
      │                  ├──► T07 ──► T08 ──► T09 ──┐
T02 ──┼──► T05           │                         │
      └──► T06 ──────────┘                         ├──► T12
T03 ──► T04                                        │
T01 + T03 ────────────────────────► T11 ───────────┘
T04+T05+T06 ──────────────────────► T10 ───────────┘
```

---

## 与 Spec AC 映射

| Spec AC | 主要任务 |
|---------|----------|
| AC-I1 | T05、T07 |
| AC-I2 | T02、T05 |
| AC-I3 | T04、T10 |
| AC-R1 | T06、T10 |
| AC-R2 | T04、T10 |
| AC-R3 | T06、T10 |
| AC-R4 | T06、T10 |
| AC-R5 | T04、T06、T10 |
| AC-R6 | T05、T10 |
| AC-R7 | T03、T11 |
| AC-R8 | T04、T10 |
| AC-S1 | T07、T08、T09 |
| AC-S2 | T01、T11 |
| AC-P1 | T05、T10 |
| AC-P2 | T04、T10 |

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 T01–T12，对齐 Plan v1.1.0 |
| 1.0.1 | 2026-12-14 | 三项检查：锁 T04 intent_routed 归属；T06 chitchat 固定模板 |

---

## 三项检查记录（v1.0.1）

| # | 检查项 | 结果 |
|---|--------|------|
| 1 | 每项含计划依据、依赖、文件范围、完成标准、验证命令 | **通过**（T01–T12；文件范围=`允许修改的文件`） |
| 2 | 依赖为有向无环 | **通过**（见 DAG；无环） |
| 3 | 技术方案均可追溯 Spec/Plan | **通过**（v1.0.1 已消除 T04/T06 任务内分叉） |

## Implement 记录

| 项 | 内容 |
|----|------|
| 状态 | **T01–T12 完成** |
| 回归 | 意图子集 45 passed；全量 `tests/` **152 passed** |
| 问题分类 | 仅纯编码（loguru vs stdlib caplog；reply 测 mock 路径）—留在 Implement 修复 |
| 回退 Spec/Plan/Tasks | 无 |

**Validate：** `docs/VALIDATE-REPORT-INTENT-ROUTE.md` → **Conditional Pass**；建议合入。
