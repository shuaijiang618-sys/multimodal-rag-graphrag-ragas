# Tasks：Tool / Retriever / LLM Registry；合并双份 workflow

| 项 | 内容 |
|----|------|
| 任务清单 ID | TASKS-REGISTRY-WORKFLOW-UNIFY-001 |
| 版本 | **1.0.2** |
| 对应 Plan | `docs/plan-registry-workflow-unify.md` **v1.0.1（Locked）** |
| 对应 Spec | `docs/spec-registry-workflow-unify.md` **v1.1.0（Clarified）** |
| 约定 | 每任务 **≤3 个文件**；仅实现 Plan 已写方案；禁止改评估路由阈值/人审语义/Jail/Filter/Checkpointer/Intent 路由表业务含义/CTX/入口限流/Egress；不覆盖其它 `docs/tasks*.md`；不新增 REGISTRY_* 实现档案 env；不新增 `my_llm.resolve*` API |
| 路径前缀 | 代码相对 `代码/Multimodal_RAG/`；文档相对仓库 `docs/` |

**执行顺序：** 按 Task ID 数字序；有依赖须先完成依赖。

**阶段对照：** T01–T02 → Plan P1；T03–T05 → P2；T06–T08 → P3；T09–T10 → P4。

---

## Task T01 — Registry 内核（Store / 异常 / API）

**任务名称：** 实现 `capability_registry` 内核：规范化 ID、register/resolve、拒重复、未知失败、测试重置  

**计划依据：** Plan D2–D7、D21；Spec AC-L3、AC-T3、AC-R2、AC-I1、B-7、E-1、E-3  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/capability_registry.py`（新建）
2. `代码/Multimodal_RAG/tests/test_registry_core.py`（新建）

**实施内容：**
- 实现 `RegistryStore(kind: str)`：`normalize_id`（`strip().lower()`；空串非法 → `RegistryLookupError`）。
- API：`register(logical_id, factory)`、`resolve(logical_id)`、`unregister(logical_id)`、`reset_for_tests()`；`factory` 为零参可调用，`resolve` 时调用。
- 未知 ID → `RegistryLookupError(kind, logical_id)` + 日志 `[registry] result=unknown_id …`。
- 重复 register（归一后同 ID）→ `RegistryDuplicateError` + `[registry] result=duplicate_id …`（拒绝后写）。
- factory 抛出时：打 `[registry] result=resolve_failed …` 后**原样向上抛**（含 `ConfigMissingError`）；禁止吞掉返回假对象；本任务**不**引入 `RegistryResolveError`。
- 导出单例：`llm_registry` / `tool_registry` / `retriever_registry`（本任务可先空表，**不**实现 `ensure_defaults` 真实挂载——留给 T02）。
- 单测：大小写归一命中；未知失败；重复拒绝；注入 Fake 后 resolve；消息/日志断言无 `sk-` 样例密钥子串。

**完成标准：**
- 模块可 import；`test_registry_core.py` 全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_registry_core.py -q
```

**禁止扩展范围：**
- 禁止本任务改 `workflow*.py` / `search_node.py` / `my_llm.py`。
- 禁止实现远程 Registry / 实现档案 env。
- 禁止引入 `[registry-config]` 前缀。

---

## Task T02 — ensure_defaults 与默认逻辑 ID

**任务名称：** 懒登记五个默认 factory，并覆盖 L/T/R/I 解析验收单测  

**计划依据：** Plan D1、D8、D10、D11、D20；Spec AC-L1、AC-L2、AC-T1、AC-T2、AC-R1、AC-I1、B-1、B-2  

**依赖任务：** T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/capability_registry.py`
2. `代码/Multimodal_RAG/tests/test_registry_defaults.py`（新建）

**实施内容：**
- 实现 `ensure_defaults()`：幂等懒登记（首次 resolve 自动调用或显式调用一次）：
  - `llm.text` → `my_llm.get_llm`
  - `llm.multimodal` → `my_llm.get_multimodal_llm`
  - `tool.search_context` → 返回既有 `graph.tools.search_context`
  - `tool.web_search` → 返回既有 `graph.tools.my_search`
  - `retriever.kb_default` → 与现 `_get_retriever()` 等价的 `MilvusRetriever` 构造（延迟 import，避免循环依赖）
- `resolve` 入口确保先 `ensure_defaults()`（若尚未执行）。
- 单测（Fake/monkeypatch，无实网硬门禁）：
  - AC-L1/L2：resolve 文本/多模态得 Fake；
  - AC-T1/T2：resolve 两工具；T2 断言 `resolve("tool.web_search") is my_search`（同一对象）；
  - AC-R1：注入/ Fake retriever；
  - AC-I1：`reset_for_tests` 后覆盖注册得替身；
  - B-1：多模态关闭时 multimodal resolve 抛 `ConfigMissingError`；
  - 缺配置失败路径不泄密钥。

**完成标准：**
- 五个默认 ID 可解析（Fake 下）；`test_registry_defaults.py` 全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_registry_core.py tests/test_registry_defaults.py -q
```

**禁止扩展范围：**
- 禁止本任务改图拓扑 / 双 workflow。
- 禁止改 `my_search` 的 Egress/`run_tool` 语义。
- 禁止新增 `my_llm` 对外 resolve API（D26）。

---

## Task T03 — Retriever 生产路径改走 Registry

**任务名称：** `search_node` 知识库检索器改为 `retriever_registry.resolve`  

**计划依据：** Plan D9(b)、D18；Spec AC-R1、AC-P1  

**依赖任务：** T02  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/search_node.py`
2. `代码/Multimodal_RAG/tests/test_registry_retriever_wire.py`（新建）

**实施内容：**
- `_get_retriever()`（或等价调用点）改为 `retriever_registry.resolve("retriever.kb_default")`。
- 保持既有检索调用 / `resilient_call` / Filter 错误处理语义不变。
- 单测：monkeypatch registry 注入 FakeRetriever，断言节点路径取到 Fake（可不打 Milvus）。

**完成标准：**
- 源码无旁路直接 `MilvusRetriever(...)` 作为生产默认（测试 Fake 除外）；单测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_registry_retriever_wire.py -q
```

**禁止扩展范围：**
- 禁止改 Jail / Egress / 评估阈值。
- 禁止本任务合并 workflow。

---

## Task T04 — Intent / Prepare 的 LLM 改走 Registry

**任务名称：** `intent_node` 与 `prepare_context_node` 生产 LLM 经 `llm_registry.resolve`  

**计划依据：** Plan D9(c)、D26；Spec AC-L1、AC-L2、AC-P2  

**依赖任务：** T02  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/intent_node.py`
2. `代码/Multimodal_RAG/graph/prepare_context_node.py`
3. `代码/Multimodal_RAG/tests/test_registry_llm_wire_intent_prepare.py`（新建）

**实施内容：**
- 将生产路径 `get_llm()` / `get_multimodal_llm()` 替换为：
  - 文本：`llm_registry.resolve("llm.text")`
  - 多模态：`llm_registry.resolve("llm.multimodal")`
- **不**新增 `my_llm` 转发 API；Fake 测试仍可通过对 registry 注入或 monkeypatch factory。
- 不改变 Intent 分类业务含义 / CTX 摘要语义。
- 单测：注入 Fake LLM，断言节点调用拿到 Fake。

**完成标准：**
- 两文件生产取 LLM 经 registry；单测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_registry_llm_wire_intent_prepare.py -q
```

**禁止扩展范围：**
- 禁止改 `route_by_intent` 映射表内容。
- 禁止本任务改 `evaluate_node` / workflow 拓扑（留给后续 Task）。

---

## Task T05 — Evaluate 的 LLM 改走 Registry

**任务名称：** `evaluate_node` 生产 LLM 经 `llm_registry.resolve("llm.text")`  

**计划依据：** Plan D9(c)、D26；Spec AC-L1、AC-P2  

**依赖任务：** T02  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/evaluate_node.py`
2. `代码/Multimodal_RAG/tests/test_registry_llm_wire_evaluate.py`（新建）

**实施内容：**
- 评估用 LLM 改为 `llm_registry.resolve("llm.text")`（保持既有 LangchainLLMWrapper 等用法）。
- **不**改变评估分数阈值 0.7 业务含义。
- 单测：注入 Fake，断言 resolve 被使用（或返回 Fake）。

**完成标准：**
- 生产路径经 registry；阈值语义未改；单测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_registry_llm_wire_evaluate.py -q
```

**禁止扩展范围：**
- 禁止修改评分阈值常量/路由阈值语义。
- 禁止本任务抽图 / 改 Gradio。

---

## Task T06 — 新建权威图模块 `qa_graph`

**任务名称：** 新建 `graph/qa_graph.py`：`build_qa_graph` + 惰性单例 `get_qa_graph`，工具/LLM 经 Registry  

**计划依据：** Plan D9(a)、D12、D16、D24、D25；Spec AC-U1、AC-U2、AC-U3、AC-T1、AC-T2  

**依赖任务：** T02、T03、T04、T05  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/qa_graph.py`（新建）
2. `代码/Multimodal_RAG/tests/test_qa_graph_meta.py`（新建）

**实施内容：**
- 将现 `workflow.py` 中的**图节点函数与 StateGraph 搭建/compile**复制构建为 `qa_graph.py`（本任务不改入口文件；T07/T08 再删除旧搭建）。
- 工具列表：`[tool_registry.resolve("tool.search_context")]`；联网：`[tool_registry.resolve("tool.web_search")]`。
- 图内 chatbot 等取多模态/文本 LLM：经 `llm_registry.resolve`（与 D9 一致）。
- 导出 `build_qa_graph() -> CompiledGraph`；`get_qa_graph()` 惰性单例（首次 build 并缓存）。
- `compile(..., interrupt_before=["human_approval"])` **必须**保留。
- 单测/元数据断言（D24/D25）：节点集合至少含 `search_context`、`web_search_node`、`human_approval`、`intent_node`、`first_chatbot`、`evaluate_node`；源码或编译配置含 `interrupt_before` 与 `human_approval`；`get_qa_graph() is get_qa_graph()`。
- **本任务不修改** `workflow.py` / `workflow_gradio.py`（允许短暂双份并存，T07/T08 收敛）。

**完成标准：**
- `get_qa_graph()` 可调用（测试可 Fake 重依赖）；元数据单测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_qa_graph_meta.py -q
```

**禁止扩展范围：**
- 禁止删除人审中断点。
- 禁止改 Intent 路由表业务含义。
- 禁止本任务改入口文件（T07/T08）。

---

## Task T07 — CLI workflow 薄适配

**任务名称：** `workflow.py` 删除本地 StateGraph 搭建，改为共用 `get_qa_graph` 并 re-export  

**计划依据：** Plan D13、D23、D15；Spec AC-U1、AC-U3、B-6  

**依赖任务：** T06  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow.py`
2. `代码/Multimodal_RAG/tests/test_workflow_thin_adapter.py`（新建）

**实施内容：**
- 删除本文件内 `StateGraph(` / `builder.add_node` / `builder.add_edge` / 本地 `compile` 搭建。
- `from graph.qa_graph import get_qa_graph`；模块级 **`graph = get_qa_graph()`**（Plan D23 re-export；指向单例）。
- 保留 `execute_graph` 等 CLI 入口、打印、限流入口包装既有行为。
- 源码门禁单测：文件中无 `StateGraph(`；含 `get_qa_graph`；人审中断权威配置仍在 `qa_graph`（本文件不得删除后无替代）。

**完成标准：**
- CLI 模块为薄适配；门禁测绿；既有 CLI 相关测无回归（若有）。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_workflow_thin_adapter.py -q
```

**禁止扩展范围：**
- 禁止本任务大改 Gradio 文件（留给 T08）。
- 禁止削弱 `run_qa_guarded` / 限流挂载。

---

## Task T08 — Gradio workflow 薄适配与双入口一致

**任务名称：** `workflow_gradio.py` 共用同一 `get_qa_graph` 单例；保留 UI/`submit_llm`  

**计划依据：** Plan D14、D15、D23、D24；Spec AC-U1、AC-U2、AC-U4、B-4  

**依赖任务：** T06、T07  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow_gradio.py`
2. `代码/Multimodal_RAG/tests/test_dual_entry_graph_unify.py`（新建）

**实施内容：**
- 删除本文件内第二套 `StateGraph` 搭建；`from graph.qa_graph import get_qa_graph`；re-export `graph = get_qa_graph()`。
- 保留 Gradio UI、`submit_llm` 流式与人审恢复交互。
- 单测（AC-U4）：
  - 两入口模块均 `from graph.qa_graph import get_qa_graph`；
  - `graph.workflow.graph is graph.workflow_gradio.graph`（同一 `get_qa_graph()` 单例）；
  - 无第二套 `StateGraph(`。

**完成标准：**
- 双入口薄适配；单例一致；门禁测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_dual_entry_graph_unify.py tests/test_workflow_thin_adapter.py -q
```

**禁止扩展范围：**
- 禁止改评估阈值 / Intent 表。
- 禁止要求实网双入口联跑为硬门禁。

---

## Task T09 — CONFIG 文档化默认逻辑 ID

**任务名称：** 在 CONFIG 中文档化五个默认 Registry 逻辑 ID（无实现档案 env）  

**计划依据：** Plan D19、D1；Spec AC-C1、BR-10  

**依赖任务：** T02  

**允许修改的文件：**
1. `docs/CONFIG.md`
2. `代码/Multimodal_RAG/tests/test_registry_config_doc.py`（新建）

**实施内容：**
- 在 `docs/CONFIG.md` 增加「Capability Registry 默认逻辑 ID」表，列出并说明：
  `llm.text`、`llm.multimodal`、`tool.search_context`、`tool.web_search`、`retriever.kb_default`。
- 明确本迭代**无** REGISTRY_* 实现档案切换变量。
- 文档 rg 单测：五 ID 字符串均出现在 CONFIG.md。

**完成标准：**
- 部署方无需读源码可知默认 ID；文档门禁绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_registry_config_doc.py -q
```

**禁止扩展范围：**
- 禁止新增实现档案 env 并写入 Settings。
- 禁止改其它无关配置语义。

---

## Task T10 — 并存门禁、泄密与全量回归

**任务名称：** AC-C2/P1/P2 源码与行为门禁 + 全量 pytest  

**计划依据：** Plan D10、D16–D18、D20、§9 DoD；Spec AC-C2、AC-P1、AC-P2、AC-U3  

**依赖任务：** T07、T08、T09  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_registry_ac_combo.py`（新建）
2. `代码/Multimodal_RAG/tests/test_registry_coexist_gates.py`（新建）

**实施内容：**
- `test_registry_ac_combo.py`：未知 ID / 缺配置失败消息不含密钥样例；`tool.web_search` resolve 对象仍为走 `run_tool` 的 `my_search`（源码或属性门禁）。
- `test_registry_coexist_gates.py`：
  - `qa_graph` 含 `interrupt_before` + `human_approval`；
  - 不修改/放宽 path_jail、egress 关键断言（可 rg 或调用既有符号）；
  - Intent 路由表文件无本任务引入的业务映射篡改（可用关键映射片段快照或 rg `route_by_intent` 仍被 qa_graph 使用）。
- 跑全量 pytest 回归（验证命令中执行；失败则修**本清单已允许文件**范围内问题；若必须改其它文件则停并上报，不擅自扩 scope）。

**完成标准：**
- 组合/并存门禁绿；全量 pytest 绿；DoD 清单可勾。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_registry_ac_combo.py tests/test_registry_coexist_gates.py -q && python -m pytest -q
```

**禁止扩展范围：**
- 禁止把实网 LLM/Milvus/智谱冒烟设为合入硬门禁。
- 禁止削弱 Jail/Filter/Egress/限流/人审。
- 禁止借回归之机做与本 Spec 无关重构。

---

## 任务总表

| Task | 名称摘要 | 依赖 | 主 AC |
|------|----------|------|-------|
| T01 | Registry 内核 | — | L3, T3, R2, I1 |
| T02 | ensure_defaults | T01 | L1–L2, T1–T2, R1, I1 |
| T03 | retriever 挂载 | T02 | R1, P1 |
| T04 | intent/prepare LLM | T02 | L1–L2 |
| T05 | evaluate LLM | T02 | L1 |
| T06 | qa_graph 权威图 | T02–T05 | U1–U3, T1–T2 |
| T07 | workflow 薄适配 | T06 | U1, U3 |
| T08 | Gradio 薄适配 + 单例 | T06, T07 | U1, U2, U4 |
| T09 | CONFIG 默认 ID | T02 | C1 |
| T10 | 并存 + 全量回归 | T07–T09 | C2, P1, P2, DoD |

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版；按 Plan v1.0.1 P1–P4 拆 T01–T10；每任务 ≤3 文件 |
| 1.0.1 | 2026-12-14 | 三项检查：锁死 T02/T06/T07/T08 软「或」表述；确认 DAG 与 Spec/Plan 对齐 |
| 1.0.2 | 2026-12-14 | Implement 反馈：双入口源码门禁改为锚定 `qa_graph`（T10 并存回归） |

---

**下一步（SDD）：** 按 T01→T10 执行 Implement → Validate。
