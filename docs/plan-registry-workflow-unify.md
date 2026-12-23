# Plan：Tool / Retriever / LLM Registry；合并双份 workflow

| 项 | 内容 |
|----|------|
| 计划 ID | PLAN-REGISTRY-WORKFLOW-UNIFY-001 |
| 版本 | **1.0.1** |
| 状态 | **Locked**（设计决策已拍板，可拆 Tasks） |
| 日期 | 2026-12-14 |
| 对应 Spec | `docs/spec-registry-workflow-unify.md` **v1.1.0**（SPEC-REGISTRY-WORKFLOW-UNIFY-001，Clarified） |
| 宪法引用 | `docs/constitution.md` §3（架构分层）、§5.3、§6.1 |
| 前置依赖 | SPEC-CFG-EXT；Intent/CTX；Jail/Filter；Rate；Egress；`my_llm.get_llm` / `get_multimodal_llm`；`graph/tools.py`；`search_node._get_retriever`；双入口 `execute_graph` / `submit_llm` |
| SDD 约束 | **不修改** Spec AC；不覆盖其它 Plan；**不改**评估阈值 0.7、人审、Jail、Filter、CHK、Intent、CTX、限流、Egress 已锁定语义 |
| 修订说明 | v1.0.1：三项验证锁死 D6/D8/D9/D12/D15/D21 与 my_llm/U2 软分叉；v1.0.0 Locked |

> **For agentic workers:** Implement via Tasks checklist；每任务自带测试门禁。本 Plan 已锁定决策，Tasks 不得重新打开并行可选方案。

**Goal:** 按逻辑 ID 解析 LLM/Tool/Retriever，并将 CLI/Gradio 问答图收敛为单一权威拓扑。

**Architecture:** 进程内三类 Registry（可测注入、拒重复、缺配置显式失败）+ `qa_graph.build_qa_graph` / 惰性单例 `get_qa_graph()`；`workflow.py` / `workflow_gradio.py` 仅保留入口 I/O，**共用同一** `get_qa_graph()` 单例。

**Tech Stack:** 现有 LangGraph `StateGraph`、LangChain tools、`my_llm` 工厂、`MilvusRetriever`；不引入新 DI 框架 / 远程 Registry。

## Global Constraints

- 不得削弱 Jail / Filter / Egress allowlist / 工具沙箱 / 入口限流 / Intent 路由表 / CTX / 评估 0.7 / `interrupt_before=['human_approval']`。
- 错误与日志不回显 API 密钥与口令。
- 本迭代不外置「实现档案名」切换（Q6）；默认逻辑 ID 必须文档化。
- Spec 行为优先；本 Plan 只定实现手段。

---

## 0. 已拍板决策清单（Locked Decisions）

| ID | 决策 | 来源 |
|----|------|------|
| D1 | 默认逻辑 ID（唯一集合）：`llm.text`、`llm.multimodal`、`tool.search_context`、`tool.web_search`、`retriever.kb_default` | Q1 / AC-L* / AC-T* / AC-R* / AC-C1 |
| D2 | ID 规范化：解析与注册前 `id.strip().lower()`；空串视为非法 ID → 失败 | Q2 / B-7 / BR-8 |
| D3 | 新建 **`utils/capability_registry.py`**：三类注册表共用同一内核 `RegistryStore`；对外导出 `llm_registry` / `tool_registry` / `retriever_registry` 单例（可 `reset_for_tests()`） | AC-L* / AC-T* / AC-R* / AC-I1 |
| D4 | API（唯一）：`register(logical_id, factory)`、`resolve(logical_id) -> Any`、`unregister(logical_id)`（测试用）、`reset_for_tests()`；`factory` 为 **零参可调用**，`resolve` 时调用并返回实例/工具对象 | AC-I1 / BR-1 |
| D5 | 未知 ID → 抛 **`RegistryLookupError`**（含 `kind`、`logical_id`）；日志 **`[registry] result=unknown_id kind=… id=…`**；消息**禁止**含密钥 | AC-L3 / AC-T3 / AC-R2 / AC-C2 / E-1 |
| D6 | 缺必需配置导致 factory 失败：**原样抛出**既有 **`ConfigMissingError`**（本迭代**不**引入 `RegistryResolveError`）；其它非预期 factory 异常同样**不吞**、向上抛出；`resolve` 在捕获前打日志 **`[registry] result=resolve_failed kind=… id=…`**（消息禁止含密钥）；**禁止**返回假成功对象 | Q4 / AC-C2 / E-2 / B-1 |
| D7 | 重复 `register` 同 ID（归一后）→ 抛 **`RegistryDuplicateError`**；**拒绝后写**；日志 **`[registry] result=duplicate_id …`** | Q3 / E-3 / BR-9 |
| D8 | 默认 factory **仅**经 **`ensure_defaults()` 懒登记**（首次任一 `resolve` 或显式调用时执行一次；**禁止**依赖「模块 import 即全量副作用登记」作为唯一路径）：`llm.text`→`get_llm`；`llm.multimodal`→`get_multimodal_llm`；`tool.search_context`→返回既有 `search_context`；`tool.web_search`→返回既有 `my_search`；`retriever.kb_default`→与现 `_get_retriever()` 等价的 `MilvusRetriever` 构造 | AC-L1 / AC-L2 / AC-T1 / AC-T2 / AC-R1 |
| D9 | **生产调用点改走 Registry**（本迭代强制集）：（a）图搭建工具列表经 `tool_registry.resolve`；（b）`search_node` 经 `retriever_registry.resolve("retriever.kb_default")`；（c）问答图节点与 intent/prepare/evaluate 等生产路径经 **`llm_registry.resolve("llm.text"|"llm.multimodal")` 直接调用**。本迭代**不**新增 `my_llm.resolve_llm` / 转发薄封装。`get_llm`/`get_multimodal_llm` **仅**作默认 factory 实现体；图/节点**不得**再硬编码第二套工具列表 | BR-1 / AC-U* |
| D10 | `tool.web_search` 仅解析出**同一** `my_search` 实现；**不**绕过 Egress/`run_tool`；联网关闭语义仍由 `my_search` 内部处理（解析成功 ≠ 调用成功） | AC-T2 / AC-P1 / BR-7 / B-2 |
| D11 | 多模态关闭时：`resolve("llm.multimodal")` **失败可感知**（沿用 `get_multimodal_llm` 的 `ConfigMissingError`）；不得返回可用假 LLM | B-1 / AC-L2 |
| D12 | 新建 **`graph/qa_graph.py`**：**唯一**权威图搭建模块；**同时**导出（1）`build_qa_graph() -> CompiledGraph`（纯搭建，供测试可强制重建）；（2）**`get_qa_graph()`** 进程内惰性单例（首次调用 `build_qa_graph` 并缓存）。生产入口**只允许** `get_qa_graph`；内含节点/边/`interrupt_before=['human_approval']`；工具与 LLM 绑定取自 Registry | AC-U1 / AC-U2 / AC-U3 |
| D13 | `graph/workflow.py`：**删除**重复 `StateGraph` 搭建代码（不得残留第二套 `builder.add_node/add_edge`）；改为 `from graph.qa_graph import get_qa_graph`；保留 `execute_graph` 等 CLI 入口与打印逻辑 | Q5 / AC-U1 / B-6 |
| D14 | `graph/workflow_gradio.py`：同样改为共用 `get_qa_graph()`；保留 Gradio UI / `submit_llm` 流式；**禁止**保留第二套 `builder.add_node/add_edge` 拓扑 | Q5 / AC-U1 / AC-U4 |
| D15 | 双入口行为类别一致：CLI 与 Gradio **必须**共用 `get_qa_graph()` 返回的**同一单例** `CompiledGraph`；AC-U4 以**源码门禁 + 图元数据断言**验收（节点名集合、条件边目标类别、`interrupt_before`），**不**要求本迭代双入口实网联跑为硬门禁 | AC-U2 / AC-U4 |
| D16 | 人审：`build_qa_graph` 编译参数必须含 `interrupt_before` 且包含 **`human_approval`**；Tasks 源码门禁禁止删除 | AC-U3 / E-4 / BR-4 |
| D17 | Intent 路由：继续使用既有 `route_by_intent` 映射表；合并时**只搬迁**搭建代码，**不改**映射业务含义 | AC-P2 / BR-5 |
| D18 | 安全并存：不修改 `path_jail`、Filter 校验语义、`egress_policy`/`tool_sandbox`/`my_search`→`run_tool` 链路；Registry 只换装配入口 | AC-P1 |
| D19 | 本迭代 **不**新增 REGISTRY_* 实现档案环境变量（Q6）；CONFIG.md 增加「默认逻辑 ID」表即可满足 AC-C1 | Q6 / AC-C1 / BR-10 |
| D20 | 测试：`reset_for_tests()` 后可 `register` Fake；单测覆盖未知 ID、重复注册、注入命中、缺配置失败不泄密；实网 LLM/Milvus/智谱 **非**合入硬门禁 | AC-I1 / DoD |
| D21 | 日志前缀本迭代**仅** **`[registry]`**（unknown_id / duplicate_id / resolve_failed）；**不**引入 `[registry-config]` | Spec §3.7 |
| D22 | **不**引入远程插件市场、FastAPI 唯一入口、YAML 热更新 Registry 控制面 | Spec §8 |
| D23 | 兼容：`workflow` / `workflow_gradio` 均 **re-export** `graph = get_qa_graph()`（模块加载时调用或惰性属性，语义上指向同一单例），满足 `from graph.workflow import graph` | B-6 |
| D24 | AC-U4「抽样」最小集：**必须**断言共享图含节点 `search_context`、`web_search_node`、`human_approval`，且 `interrupt_before` 含 `human_approval`；CLI/Gradio 模块均引用 `get_qa_graph`；**必须**断言两边 `get_qa_graph()` 身份同一（`is`） | AC-U4 |
| D25 | AC-U2 验证：**必须**断言权威图节点名集合包含既有关键节点（至少 D24 所列 + `intent_node` / `first_chatbot` / `evaluate_node`）；**禁止**将节点快照断言标为可选 | AC-U2 |
| D26 | `my_llm.py` 本迭代：**不**新增对外 resolve API；保留 `get_llm` / `get_multimodal_llm` / `invoke_llm_resilient` 既有表面 | D9 |

---

## 0.1 架构师速览（≤5 分钟）

| 项 | 一句话 |
|----|--------|
| Registry | `capability_registry`：按逻辑 ID `register`/`resolve`；拒重复；未知/缺配置显式失败 |
| 默认 ID | `llm.text` / `llm.multimodal` / `tool.search_context` / `tool.web_search` / `retriever.kb_default` |
| 单图 | `graph/qa_graph.py` → `get_qa_graph()`；双入口薄适配 |
| 安全 | 不绕过 Jail/Filter/Egress；保留人审中断；不改 Intent 表 |
| 测试 | Fake 注入 + 未知/重复/泄密门禁；实网非硬门禁 |

---

## 1. 目标与非目标

### 1.1 目标

1. 三类能力按逻辑 ID 可解析、可注入、失败可区分；  
2. CLI/Gradio 共用单一权威图拓扑；  
3. 文档化默认 ID；密钥不泄露；  
4. 与 Jail/Egress/Intent/人审等并存且不削弱。

### 1.2 非目标

与 Spec §8 一致：无远程 Registry 市场、无强制新 HTTP 网关、不改 Intent/评估/Jail/Egress/限流语义、不外置实现档案切换。

---

## 2. 技术选型（全部已锁定）

| 决策 | 选型（终稿） | 理由 |
|------|----------------|------|
| 注册表 | 进程内 dict + factory 可调用 | 可测、零新依赖 |
| ID 策略 | strip + lower | Q2 |
| 重复策略 | 拒绝后写 | Q3 |
| 缺配置 | 显式失败 | Q4 |
| 图合并 | 抽出 `qa_graph.py`；双文件薄适配 | Q5 / AC-U1 |
| 档案切换 | 本迭代不做 | Q6 |

**明确不引入：** 远程控制面、新 DI 容器品牌、双图继续并行演进、实现档案 env 开关。

---

## 3. 架构

### 3.1 Registry

```
ensure_defaults()
  register("llm.text", get_llm)
  register("llm.multimodal", get_multimodal_llm)
  register("tool.search_context", lambda: search_context)
  register("tool.web_search", lambda: my_search)
  register("retriever.kb_default", lambda: MilvusRetriever(...))

resolve(id)
  → normalize(id)
  → lookup factory | RegistryLookupError
  → call factory | 配置失败显式抛出
```

### 3.2 单图 + 双入口

```
get_qa_graph()  # 惰性单例；内部首次 build_qa_graph() 并缓存
  → tools = [tool_registry.resolve("tool.search_context")]
  → web_tools = [tool_registry.resolve("tool.web_search")]
  → LLM 经 llm_registry.resolve(...)
  → compile(interrupt_before=["human_approval"])

workflow.execute_graph ──┐
                         ├──→ 同一 get_qa_graph() 单例（is）
workflow_gradio.submit_llm ┘
```

### 3.3 错误分类（锁定）

| 类别 | 异常 / 信号 | 用户/日志 |
|------|-------------|-----------|
| 未知 ID | `RegistryLookupError` | `[registry] unknown_id`；无密钥 |
| 重复注册 | `RegistryDuplicateError` | `[registry] duplicate_id` |
| 解析期配置缺失 | **`ConfigMissingError` 原样抛出**（D6） | `[registry] resolve_failed`；无密钥 |
| 工具出站/配额 | 既有 Egress/沙箱 | 不改文案语义 |

---

## 4. 配置

| 项 | 本迭代 | 说明 |
|----|--------|------|
| 默认逻辑 ID | **固定** D1 | 写入 `docs/CONFIG.md`（AC-C1） |
| 实现档案 env | **无** | Q6 |
| 既有 LLM_/ENABLE_*/EGRESS_* 等 | 不变 | factory 内部继续读 Settings |

---

## 5. 代码接触面

| 路径 | 变更 |
|------|------|
| `utils/capability_registry.py` | **新建** Store + 三类 registry + 异常 + `ensure_defaults` |
| `graph/qa_graph.py` | **新建** 权威图搭建 + `get_qa_graph` |
| `graph/workflow.py` | 删重复搭建；共用图；保留 CLI 入口；re-export `graph` |
| `graph/workflow_gradio.py` | 删重复搭建；共用图；保留 Gradio/`submit_llm` |
| `graph/search_node.py` | `_get_retriever` → `retriever_registry.resolve` |
| `graph/intent_node.py` / `prepare_context_node.py` / `evaluate_node.py`（及原 workflow 内 chatbot 迁入 `qa_graph` 后的节点） | 生产 LLM 经 `llm_registry.resolve`（D9） |
| `my_llm.py` | **不改对外 API**（D26）；`get_llm`/`get_multimodal_llm` 仅作默认 factory |
| `docs/CONFIG.md` | 默认逻辑 ID 表 |
| `tests/test_registry_*.py` / `tests/test_qa_graph_unify_*.py` | AC 单测与源码门禁 |

**不修改语义：** `path_jail`、`egress_policy`、`tool_sandbox`、Intent 路由表、评估阈值、`interrupt_before` 集合（仅确保仍含 `human_approval`）。

---

## 6. 逐条验收标准覆盖

### 6.1 LLM Registry

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-L1** | `ensure_defaults` 登记 `llm.text`→`get_llm`；`llm_registry.resolve("llm.text")` 返回可用文本 LLM | **单测** monkeypatch `get_llm` 返回 Fake，resolve 得同一对象 |
| **AC-L2** | `llm.multimodal`→`get_multimodal_llm`；启用且配置满足时 resolve 成功 | **单测** Fake + enable_multimodal |
| **AC-L3** | `resolve("llm.nope")` → `RegistryLookupError`；`str(exc)` / 日志不含密钥子串 | **单测** |

### 6.2 Tool Registry

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-T1** | `resolve("tool.search_context")` 得到可 bind 的上下文工具（名/可 invoke） | **单测** |
| **AC-T2** | `resolve("tool.web_search")` 得到 `my_search`；源码仍经 `run_tool`；不新增旁路 | **单测** + **源码门禁**（`my_search` 含 `run_tool`） |
| **AC-T3** | 未知 tool ID → `RegistryLookupError`；不泄密钥 | **单测** |

### 6.3 Retriever Registry

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-R1** | `resolve("retriever.kb_default")` 返回检索器对象（Fake factory 可注入） | **单测** 注入 FakeRetriever |
| **AC-R2** | 未知 retriever ID → `RegistryLookupError` | **单测** |

### 6.4 注入

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-I1** | `reset_for_tests` → `register(id, fake_factory)` → `resolve` 得 Fake | **单测** |

### 6.5 合并双份 workflow

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-U1** | 拓扑仅在 `qa_graph.py`；`workflow.py`/`workflow_gradio.py` **无** `StateGraph(` / `builder.add_node` 搭建 | **源码门禁** rg：两入口文件不得含独立 `StateGraph(`；且均 `from graph.qa_graph import get_qa_graph` |
| **AC-U2** | 同一 `get_qa_graph()` 单例；路由仍为既有 `route_by_intent` 等 | **源码门禁** + **必须**节点名集合断言（D25） |
| **AC-U3** | `build_qa_graph`/`compile` 含 `interrupt_before` 且含 `human_approval` | **源码门禁** + **单测**读编译配置或源码字符串 |
| **AC-U4** | D15/D24：共享单例 + 节点抽样 + 两边 `get_qa_graph() is` 同一 | **单测/门禁**（实网双入口联跑非硬门禁） |

### 6.6 配置与安全并存

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-C1** | `docs/CONFIG.md` 列出 D1 五个默认 ID 及含义；无实现档案 env | **文档 rg** |
| **AC-C2** | 未知 ID / 缺配置失败消息与日志断言不含 `sk-`/口令样例 | **单测** |
| **AC-P1** | 不改 jail/filter/egress 模块语义；`tool.web_search`→原 `my_search`→`run_tool` | **源码门禁** + 既有 egress 测回归 |
| **AC-P2** | 不改 `route_by_intent` 映射表内容；仅装配来源变化 | **源码门禁**（intent 路由表文件无业务 diff 或快照） |

### 6.7 边界 / 异常挂钩

| Spec | 挂钩 |
|------|------|
| B-1 | D11：多模态关 → multimodal resolve 失败 |
| B-2 | D10：联网关不经 Registry 绕过 |
| B-3 | 分类 registry 独立；只注入 tool 不影响 llm 默认 |
| B-4 | D13/D14：展示差异保留在入口文件 |
| B-5 | 无观测依赖 |
| B-6 | D13/D14/D23：薄适配 + re-export |
| B-7 | D2：大小写变体归一命中 |
| E-1 | D5 |
| E-2 | D6 |
| E-3 | D7 |
| E-4 | D16 |
| E-5 | D10/D18 |

---

## 7. 实施阶段（供 Tasks 拆分）

| 阶段 | 内容 | 对应 AC |
|------|------|---------|
| P1 | `capability_registry` + 异常 + defaults + 单测 L/T/R/I + 重复/大小写 | L1–L3, T1–T3, R1–R2, I1, B-7, E-1…E-3 |
| P2 | 挂载：search_node / 节点 LLM / 图工具列表改 resolve | L*, T*, R*, P1 |
| P3 | 抽出 `qa_graph.py`；双 workflow 改薄适配 + re-export | U1–U4, U3 |
| P4 | CONFIG 默认 ID 文档；泄密与并存门禁；全量 pytest | C1, C2, P1, P2, DoD |

---

## 8. 风险与回滚

| 风险 | 缓解 |
|------|------|
| 抽图时漏迁节点/边 | P3 门禁对比节点名集合；保留 interrupt_before 断言 |
| 双文件仍残留第二套 builder | AC-U1 源码门禁禁止入口文件 `StateGraph(` |
| Registry 循环 import（qa_graph↔tools↔registry） | defaults 懒加载；`ensure_defaults` 在首次 resolve 时调用；tools 工厂延迟 import |
| 破坏 `from graph.workflow import graph` | D23 re-export |

回滚：入口临时改回本地搭建（不推荐）；Registry 可通过 `register` 覆盖回直接 factory。

---

## 9. 完成定义（DoD）

- [ ] §6 每条 AC 有自动化或源码/文档门禁证据  
- [ ] Registry Fake 测必绿（含未知/重复/注入/大小写）  
- [ ] 双入口无第二套 StateGraph 搭建；`interrupt_before` 含 `human_approval`  
- [ ] CONFIG 含默认逻辑 ID 表  
- [ ] 全量 pytest 回归绿  
- [ ] 实网冒烟非硬门禁  

---

## 10. Plan 通过标准（自检）

| # | 标准 | 结果 |
|---|------|------|
| 1 | Spec 每条 AC 均有对应设计 | **通过**（§6 全表：L1–L3, T1–T3, R1–R2, I1, U1–U4, C1–C2, P1–P2；2026-12-14 复核） |
| 2 | 无「待定」或并行可选方案 | **通过**（v1.0.1 已锁死 D6/D8/D9/D12/D15/D21/D25/D26） |
| 3 | 任意两决策无矛盾 | **通过**（单例 `get_qa_graph` 与双入口薄适配一致；D6 仅 ConfigMissingError；解析成功≠联网成功；Q6 无档案 env） |
| 4 | 不改 Spec AC 原文 | **通过** |
| 5 | 与既有能力并存 | **通过**（D10/D16/D17/D18） |

---

## 11. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 Locked；逐条覆盖 Spec v1.1.0 AC；锁死 Registry API 与 `qa_graph` 单权威 |
| 1.0.1 | 2026-12-14 | 三项验证：锁死缺配置异常形态、懒 defaults、无 my_llm 薄封装、build+get 单例关系、U2/U4 必做断言、仅 `[registry]` 前缀 |

---

**SDD 状态：** Validate 完成 — 见 `docs/VALIDATE-REPORT-REGISTRY-WORKFLOW-UNIFY.md`（**Conditional Pass**；全量 pytest 275 passed）。
