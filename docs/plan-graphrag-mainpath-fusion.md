# Plan：GraphRAG 与主路径融合

| 项 | 内容 |
|----|------|
| 计划 ID | PLAN-GRAPHRAG-MAINPATH-FUSION-001 |
| 版本 | **1.0.1** |
| 状态 | **Locked**（设计决策已拍板，可拆 Tasks） |
| 日期 | 2026-12-14 |
| 对应 Spec | `docs/spec-graphrag-mainpath-fusion.md` **v1.1.0**（Clarified） |
| 宪法引用 | `docs/constitution.md` §1、§2.3、§5、§6 |
| 前置依赖 | Intent 路由 / `qa_graph`；Settings；既有 pytest；**不**依赖实网 Neo4j |
| SDD 约束 | **不修改** Spec AC；不覆盖其它 Plan；**不改**评估 0.7、人审、Jail、限流、Egress、Registry、Worker、中间件租户、黄金集离线门禁语义 |
| 修订说明 | v1.0.1：三项验证锁死 D10/D13/D14/D17；v1.0.0 Locked |

> **For agentic workers:** Implement via Tasks；每任务 ≤3 文件。本 Plan 已锁定决策，Tasks 不得重新打开并行可选方案（禁止改回并行召回）。

**Goal:** 开关可控的 `multi_hop`→图问答主路径挂载；故障/未就绪 fail-open 到向量；统一引用；Fake 硬门禁。

**Architecture:** Settings 开关 → Intent 条件 normalize → `graph_qa_node`（可注入端口）→ `graph_answer_node` → `route_evaluate_node`；失败边 → `first_chatbot`。

**Tech Stack:** 现有 Python / LangGraph / pytest；图后端为 **Protocol + Null/Fake**（本迭代**不**接线生产 Neo4j；文档可不写 NEO4J 必填项）。

## Global Constraints

- 不得削弱 Jail / 限流 / 人审 / 租户 / Egress / Registry / Worker / 0.7 / 黄金集 Fake 门禁。
- 硬门禁不得 import 实连 Neo4j 驱动作为必选路径。
- 日志不回显密钥。

---

## 0. 已拍板决策清单（Locked Decisions）

| ID | 决策 | 来源 |
|----|------|------|
| D1 | Settings：`GRAPHRAG_ENABLED` 默认 **false**；布尔解析与中间件同风格：缺省/空→false；`1/true/yes/on`→true；`0/false/no/off`→false；**其它→false** + `[graph-config]` | Q1 / Q6 / AC-G1 |
| D2 | **不**新增 `NEO4J_*` 配置项（本迭代 CONFIG 仅 `GRAPHRAG_ENABLED`）；实现与 CI **禁止**依赖实连 Neo4j | Q4 / AC-G2 |
| D3 | 新建 **`utils/graph_qa.py`**：`GraphQAPort` Protocol：`is_ready() -> bool`；`ask(question: str) -> GraphQAResult`；`GraphQAResult` 字段唯一：`answer: str`、`evidence: list[GraphEvidence]`；`GraphEvidence` 字段唯一：`id_or_key: str`、`snippet: str`（**无**其它必选字段） | AC-S2 / AC-C1 |
| D4 | 默认端口 = **`NullGraphQA`**：`is_ready()→False`；`ask` 不得被成功路径依赖 | AC-D1 / AC-S1 |
| D5 | `set_graph_qa_for_tests(port|None)` / `reset_graph_qa_for_tests()`；`get_graph_qa() -> GraphQAPort` | AC-G2 |
| D6 | 新建 **`utils/citations.py`**：`Citation` 为 `@dataclass`：`source_type: Literal["vector","graph"]`、`id_or_key: str`、`snippet: str`；`citations_from_vector_docs(docs) -> list[Citation]`；`citations_from_graph_evidence(evidence) -> list[Citation]`；`merge_citations(*lists) -> list[Citation]`（去重键=`(source_type,id_or_key)`，保序） | Q5 / AC-C1 |
| D7 | 向量 docs→Citation：`source_type="vector"`；`id_or_key` 优先级 `filename`→`id`→`doc_id`→`"vector_anon_{i}"`；`snippet`=`text` 截断 ≤200 字 | AC-C1 |
| D8 | 图 evidence→Citation：`source_type="graph"`；直接映射 `id_or_key`/`snippet`（空 snippet→`""` 仍保留条目若 key 非空；key 空则跳过） | AC-C1 |
| D9 | Intent：**仅当** `GRAPHRAG_ENABLED=true` **且** `get_graph_qa().is_ready()` 时，`normalize_intent("multi_hop")` **保持** `"multi_hop"`；否则 **`multi_hop`→`kb_qa`**（关闭或未就绪） | AC-S1 / AC-S2 / AC-D1 |
| D10 | 未就绪且开关 true：仅在 **`route_by_intent`** 内、执行 `multi_hop`→`kb_qa` 降级时打日志 **`[graph-degraded] reason=not_ready`**（**每次**该降级路由打一次；**不做**防抖） | Q2 / AC-D1 |
| D11 | `INTENT_ROUTE_TABLE` **新增** `"multi_hop": "graph_qa_node"`；表中必须存在该键（关闭/未就绪时因 normalize 为 `kb_qa` 而不会查到该键） | AC-S2 |
| D12 | 新建 **`graph/graph_qa_node.py`**（同文件定义 `graph_qa_node` 与 `graph_answer_node`）：`graph_qa_node(state) -> dict`：读 `input_text`；调用 `get_graph_qa().ask`；成功则写 `graph_answer`、`graph_evidence`、`citations`（经 D6 转为 `list[dict]`）、`graph_degraded=False`；**异常**则日志 `[graph-degraded] reason=ask_failed`，写 `graph_degraded=True`，**不抛穿** | AC-S2 / AC-D1 |
| D13 | `qa_graph` 挂载（唯一）：`add_node("graph_qa_node", wrap_node("graph_qa_node", graph_qa_node))`；`add_node("graph_answer_node", wrap_node("graph_answer_node", graph_answer_node))`；条件边从 `graph_qa_node`：`graph_degraded is True` → **`first_chatbot`**；否则 → **`graph_answer_node`**；**成功边** `graph_answer_node` → **`route_evaluate_node`**（与 `third_chatbot` 相同映射：`evaluate_node` | `END`）；其后既有 `evaluate_node` → `route_human_node` **不变** | AC-S2 / AC-P1 / Q8 |
| D14 | `graph_answer_node` 写回（唯一）：① `messages` 追加一条 AIMessage（content=`graph_answer`）；② `final_response=graph_answer`；③ **始终**写 `citations`（D6 产物的 dict 列表）；④ **始终**写 `context_retrieved`=将 graph citations 转为 docs 形态 `[{text: snippet, filename: id_or_key, category: "graph"}]`；**不得**删除 `interrupt_before` / `human_approval` | AC-S2 / AC-C1 / AC-P1 |
| D15 | 状态字段（`my_state.py`）：新增 `graph_answer: Optional[str]`、`graph_evidence: Optional[list]`、`citations: Optional[list]`、`graph_degraded: Optional[bool]`；缺省 None/`False` 兼容旧状态 | AC-C1 |
| D16 | **`kb_qa` 路由不变** → `first_chatbot`；`graph_qa_node` **不得**被 `kb_qa` 命中 | AC-S3 |
| D17 | 图路径成功**必须**经 D13 的 `route_evaluate_node` →（通常）`evaluate_node` → `route_human_node`（阈值 **0.7**）；**禁止**图路径直连 `END` 以跳过人审；**禁止**另设图专用评估阈值 | AC-P1 |
| D18 | CONFIG.md + `.env.example`：文档化 `GRAPHRAG_ENABLED`（默认 false）、降级、`[graph-config]`/`[graph-degraded]`、硬门禁=Fake、本迭代无 Neo4j 入库 | AC-G1 |
| D19 | 硬门禁测试：`tests/test_graph_*.py` 使用 Fake port；**禁止**测试文件 `import neo4j` / 实连；用 **AST import 门禁**（与黄金集测同风格） | Q7 / AC-G2 |
| D20 | 并存门禁（全部断言，非二选一）：源码仍含 `interrupt_before`+`human_approval`、`assert_readable_path`、`admit_or_reject`、`run_tool`、`submit_job`、`MW_TENANT_REQUIRED`、评估 `0.7`、且（`retrieve_with_rewrite_rerank` **与** `golden_set.json` 均仍存在） | AC-P1 / AC-P2 |
| D21 | 更新既有 Intent 单测：`multi_hop` 在默认（开关 false）仍→`first_chatbot`；新增开关 true+Fake ready→`graph_qa_node`；未就绪→`first_chatbot`+caplog `[graph-degraded]` | AC-S1 / S2 / D1 |
| D22 | **AC-C2**：本 Plan **不实现**并行融合；Tasks/Validate 将该 AC 标 N/A，不写失败用例强绑并行 | Spec §6.3 |
| D23 | 日志前缀唯一：`[graph-config]`、`[graph-degraded]`；不得引入与 Spec 冲突的第三前缀作为降级真相源 | Q6 |
| D24 | Registry：**本迭代不强制**把 GraphQA 登记进 capability_registry（避免扩大 Registry Spec）；仅 `get_graph_qa` 模块级解析；若后续 Registry 化另项 | 范围锁定 |
| D25 | `ops_ingest` 降级 `refuse` **保持不变** | 并存 |

---

## 0.1 架构师速览（≤5 分钟）

| 项 | 一句话 |
|----|--------|
| 开关 | `GRAPHRAG_ENABLED` 默认 false |
| 分流 | ready 时 `multi_hop`→`graph_qa_node`；否则→`kb_qa` |
| 端口 | Protocol + Null/Fake；无强制 Neo4j |
| 引用 | `Citation(source_type, id_or_key, snippet)` |
| 降级 | `[graph-degraded]` → `first_chatbot` |
| 硬门禁 | pytest Fake |

---

## 1. 目标与非目标

### 1.1 目标

意图分流挂载图问答；统一引用；fail-open；配置外置；Fake CI。

### 1.2 非目标

并行召回融合；Neo4j 抽取入库；Microsoft 社区流水线；Langfuse 成本看板；实网硬门禁；改 0.7/人审。

---

## 2. 技术选型（全部已锁定）

| 决策 | 选型（终稿） | 理由 |
|------|----------------|------|
| 策略 | 意图分流 | Q3=A |
| 图后端 | Protocol + Fake/Null | Q4/Q7 |
| 引用 | dataclass Citation 三字段 | Q5 |
| 观测 | `wrap_node("graph_qa_node")` | Q8 |
| 降级 | 路由层 not_ready + 节点 ask_failed→first_chatbot | Q2 |

**明确不引入：** 必选 neo4j 驱动为 CI 依赖、第二编排运行时、并行 fan-out 边。

---

## 3. 架构

```
intent → normalize_intent / route_by_intent
           ├─ GRAPHRAG off / !ready: multi_hop → kb_qa → first_chatbot → …向量…
           │                         (!ready 时 [graph-degraded] reason=not_ready)
           └─ GRAPHRAG on & ready:  multi_hop → graph_qa_node
                                      ├─ ok  → graph_answer_node → route_evaluate_node
                                      │                              → evaluate_node → route_human_node
                                      └─ ask_failed → first_chatbot + [graph-degraded] reason=ask_failed

kb_qa → first_chatbot（永不进 graph_qa_node）
```

### 3.1 模块

| 路径 | 职责 |
|------|------|
| `utils/settings.py` | `GRAPHRAG_ENABLED` |
| `utils/graph_qa.py` | Port / Null / get / test inject |
| `utils/citations.py` | Citation 构建 |
| `graph/intent_route_table.py` | `multi_hop`→`graph_qa_node` |
| `graph/all_router.py` | 条件 normalize + D10 日志 |
| `graph/graph_qa_node.py` | `graph_qa_node` + `graph_answer_node`（同文件） |
| `graph/qa_graph.py` | 注册节点与边 |
| `graph/my_state.py` | 状态字段 |
| `docs/CONFIG.md` / `.env.example` | 文档 |
| `tests/test_graph_*.py` / 更新 intent 测 | AC |

---

## 4. 配置

| 变量 | 默认 | 含义 |
|------|------|------|
| `GRAPHRAG_ENABLED` | `false` | 是否允许 `multi_hop` 进图路径 |

非法 → false + `[graph-config]`。

---

## 5. 逐条验收标准覆盖

| Spec AC | 设计（终稿） | 验证方式 |
|---------|--------------|----------|
| **AC-S1** | D1/D9：false/默认时 `multi_hop`→`kb_qa`→`first_chatbot`；不经 `graph_qa_node` 成功 | **单测** `route_by_intent` |
| **AC-S2** | D5 Fake ready + D11–D14：路由 `graph_qa_node`；`citations` 含 `source_type=graph` | **单测** 注入 Fake ask |
| **AC-S3** | D16：`kb_qa`→`first_chatbot`；开关 true 亦然 | **单测** |
| **AC-D1** | D9/D10 not_ready；D12/D13 ask_failed→`first_chatbot`；caplog `[graph-degraded]` | **单测** 路由 + 节点 |
| **AC-C1** | D6–D8 / D14：三字段；夹具 vector/graph | **单测** `test_citations.py` |
| **AC-C2** | D22 **N/A** | Validate 勾 N/A；**无**并行失败用例 |
| **AC-G1** | D1/D18 文档 + Settings 非法回退 | **文档门禁测** + settings 单测 |
| **AC-G2** | D19 Fake；AST 禁 neo4j | **离线 pytest 门禁** |
| **AC-P1** | D13/D17/D20 interrupt/jail/admit/tenant | **并存门禁** |
| **AC-P2** | D20 egress/registry/ingest/0.7/rewrite+golden | **并存门禁** |

---

## 6. 实施阶段（供 Tasks 拆分）

| 阶段 | 内容 | 对应 AC |
|------|------|---------|
| P1 | Settings `GRAPHRAG_ENABLED` | G1 |
| P2 | `citations.py` | C1 |
| P3 | `graph_qa.py` Port/Null/Fake inject | S2/D1/G2 |
| P4 | Intent normalize + route table | S1/S2/S3/D1 |
| P5 | `graph_qa_node` + state + qa_graph 边 | S2/D1/P1 |
| P6 | CONFIG / `.env.example` | G1 |
| P7 | 并存门禁 + 全量 pytest；更新 intent 旧测 | P1/P2/DoD |

---

## 7. 风险与缓解

| 风险 | 缓解 |
|------|------|
| 破坏既有 `test_r8_multi_hop_normalize` | D21：默认 false 保持旧断言；新测覆盖开启态 |
| 图成功跳过人审 | D13/D17 强制进 evaluate |
| 误引入并行融合范围 | D22；Tasks 禁止 |
| 实连 Neo4j 拖垮 CI | D2/D19 |

---

## 8. Definition of Done

- [ ] §5 表除 AC-C2(N/A) 外均有自动化证据  
- [ ] 全量 `pytest` 绿  
- [ ] CONFIG 已文档化  
- [ ] 未削弱 D20 所列能力  
- [ ] Validate 报告逐条取证  

---

## 9. 三项验证（Plan 自检）

| # | 检查 | 结果 | 说明 |
|---|------|------|------|
| 1 | Spec 每条 AC 在 Plan 有对应终稿设计 | **通过** | 见下表；AC-C2 按 Spec 为 N/A |
| 2 | 无「待定」/并行可选方案 | **通过（v1.0.1 修复后）** | 已锁死 D10 打点位置、D13 边、D14 写回、D2 无 NEO4J 配置项 |
| 3 | 任意两决策无矛盾 | **通过（v1.0.1 修复后）** | D13↔D17 统一经 `route_evaluate_node`；D9↔D12 互补（路由防未就绪 / 节点防 ask 失败） |

### 9.1 AC ↔ 设计追溯

| Spec AC | Plan | 状态 |
|---------|------|------|
| AC-S1 | D1, D9, D21, §5 | 覆盖 |
| AC-S2 | D5, D11–D14, §5 | 覆盖 |
| AC-S3 | D16, §5 | 覆盖 |
| AC-D1 | D4, D9, D10, D12, D13, §5 | 覆盖 |
| AC-C1 | D6–D8, D14, D15, §5 | 覆盖 |
| AC-C2 | D22 | N/A（与 Spec 一致） |
| AC-G1 | D1, D18, §5 | 覆盖 |
| AC-G2 | D2, D5, D19, §5 | 覆盖 |
| AC-P1 | D13, D17, D20, §5 | 覆盖 |
| AC-P2 | D20, §5 | 覆盖 |

### 9.2 v1.0.0 → v1.0.1 已消除的软分叉 / 矛盾

| 问题 | 处置 |
|------|------|
| D10：`normalize` **或** `route_by_intent`；防抖 **或** 每次 | **仅** `route_by_intent`；每次降级打一次 |
| D13：直连 `evaluate_node` **或**「与现网对齐」 | **唯一**：`graph_answer_node` → `route_evaluate_node` |
| D14：同文件 **或** 另文件；`context_retrieved` **或** 只留 `citations` | **同文件**；**两者都写**（citations + docs 形态 context） |
| D17 写 `route_evaluate_node` 而 D13 曾写直连 `evaluate_node` | 与 D13 对齐 |
| D2「可选 NEO4J 文档占位」 | **本迭代不新增 NEO4J_* 配置** |
| D20「golden **或** rewrite」 | 改为 **两者均须存在** |

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 Locked |
| 1.0.1 | 2026-12-14 | 三项验证：锁死 D10/D13/D14/D17/D2/D20 |

---

**SDD 状态：** Implement / Validate **Pass** — 见 `docs/VALIDATE-graphrag-mainpath-fusion.md`。
