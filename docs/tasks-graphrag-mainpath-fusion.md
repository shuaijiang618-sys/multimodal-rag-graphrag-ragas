# Tasks：GraphRAG 与主路径融合

| 项 | 内容 |
|----|------|
| 任务清单 ID | TASKS-GRAPHRAG-MAINPATH-FUSION-001 |
| 版本 | **1.0.2** |
| 对应 Plan | `docs/plan-graphrag-mainpath-fusion.md` **v1.0.1（Locked）** |
| 对应 Spec | `docs/spec-graphrag-mainpath-fusion.md` **v1.1.0（Clarified）** |
| 约定 | 每任务 **≤3 个文件**；仅实现 Plan 已写方案；禁止改评估 0.7/人审/Jail/限流阈值/Egress/Registry/Worker/中间件租户强制/黄金集门禁；**不**实现并行召回（AC-C2=N/A）；**不**新增 `NEO4J_*`；不覆盖其它 `docs/tasks*.md` |
| 路径前缀 | 代码相对 `代码/Multimodal_RAG/`；文档相对仓库 `docs/`；`.env.example` 在包根 |

**执行顺序：** 按 Task ID 数字序；有依赖须先完成依赖。

**阶段对照：** T01→P1；T02→P2；T03→P3；T04→P4；T05–T06→P5；T07→P6；T08→P7。

---

## Task T01 — Settings GRAPHRAG_ENABLED

**任务名称：** 扩展 Settings 支持图融合总开关  

**计划依据：** Plan D1、D2、D23、§4；Spec AC-G1  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/settings.py`
2. `代码/Multimodal_RAG/tests/test_settings_graphrag.py`（新建）

**实施内容：**
- 新增字段：`graphrag_enabled: bool`，alias=`GRAPHRAG_ENABLED`，**默认 false**。
- 布尔解析：缺省/空→false；`1/true/yes/on`→true；`0/false/no/off`→false；**其它→false** + 日志 `[graph-config]`。
- 单测：默认 false；`true`/`1` 开启；非法值回退 false 且 caplog 含 `[graph-config]`。
- **不**新增任何 `NEO4J_*` 字段。

**完成标准：**
- `get_settings().graphrag_enabled` 行为符合 D1；单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_graphrag.py -q
```

**禁止扩展范围：**
- 禁止实现 graph_qa / citations / 改 Intent。
- 禁止改 `RETR_*` / `MW_*` / `RATE_*` 语义。

---

## Task T02 — 统一引用 Citation

**任务名称：** 实现 Citation dataclass 与 vector/graph 构建函数  

**计划依据：** Plan D6、D7、D8；Spec AC-C1  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/citations.py`（新建）
2. `代码/Multimodal_RAG/tests/test_citations.py`（新建）

**实施内容：**
- `@dataclass Citation`：`source_type: Literal["vector","graph"]`、`id_or_key: str`、`snippet: str`。
- `citations_from_vector_docs(docs)`：D7 字段优先级与 snippet≤200。
- `citations_from_graph_evidence(evidence)`：D8；key 空跳过；snippet 空保留 `""`。
- `merge_citations(*lists)`：去重键 `(source_type, id_or_key)`，保序。
- 单测：vector/graph 可区分三字段；merge 去重保序。

**完成标准：**
- AC-C1 夹具断言全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_citations.py -q
```

**禁止扩展范围：**
- 禁止挂载 qa_graph / Intent。
- 禁止实现并行融合用例（AC-C2）。

---

## Task T03 — GraphQA 端口与 Fake 注入

**任务名称：** 实现 GraphQAPort / NullGraphQA / 测试注入  

**计划依据：** Plan D3、D4、D5、D19、D24；Spec AC-S2、AC-D1、AC-G2  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/graph_qa.py`（新建）
2. `代码/Multimodal_RAG/tests/test_graph_qa_port.py`（新建）

**实施内容：**
- `GraphEvidence` / `GraphQAResult` / `GraphQAPort`（Protocol）按 D3。
- `NullGraphQA`：`is_ready()→False`；`ask(...)` **唯一行为**：`raise RuntimeError("graph_qa_not_ready")`（成功路径不得调用；D4）。
- `get_graph_qa()` 默认 Null；`set_graph_qa_for_tests` / `reset_graph_qa_for_tests`。
- 单测：Null 未就绪且 `ask` 抛上述错误；注入 Fake ready + ask 返回固定 evidence；**AST 门禁**本测试文件不得 `import neo4j`。
- **不**登记 capability_registry（D24）。

**完成标准：**
- 端口可注入；AST 门禁绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_graph_qa_port.py -q
```

**禁止扩展范围：**
- 禁止改 Intent / qa_graph。
- 禁止引入必选 neo4j 依赖。

---

## Task T04 — Intent 条件分流 multi_hop

**任务名称：** 开关+就绪时恢复 multi_hop→graph_qa_node；否则降级 kb_qa  

**计划依据：** Plan D9、D10、D11、D16、D21、D25；Spec AC-S1、AC-S2、AC-S3、AC-D1  

**依赖任务：** T01、T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/intent_route_table.py`
2. `代码/Multimodal_RAG/graph/all_router.py`
3. `代码/Multimodal_RAG/tests/test_intent_route_table.py`（更新期望键并追加 Graph 分流用例；≤3 文件内吸收原拟新建 `test_graph_intent_route`）

**实施内容：**
- `INTENT_ROUTE_TABLE` 增加 `"multi_hop": "graph_qa_node"`（D11）。
- `normalize_intent`：仅当 `get_settings().graphrag_enabled` **且** `get_graph_qa().is_ready()` 时保留 `multi_hop`；否则 `multi_hop`→`kb_qa`（D9）；`ops_ingest`→`refuse` 不变（D25）。
- `route_by_intent`：当开关 true 且因未就绪将 `multi_hop` 降为 `kb_qa` 时，打日志 `[graph-degraded] reason=not_ready`（每次，无防抖）（D10）。
- 同步更新 `test_intent_route_table` 期望含 `multi_hop`；追加单测（D21）：默认/false → `first_chatbot`；true+Fake ready → `graph_qa_node`；true+未就绪 → `first_chatbot` + caplog；`kb_qa` 始终 `first_chatbot`（D16）。

**完成标准：**
- AC-S1/S2/S3 与 not_ready 分支单测绿；既有默认 false 下 multi_hop→first_chatbot 行为保持。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_intent_route_table.py tests/test_intent_route_by_intent.py tests/test_intent_ac_combo.py -q
```

**禁止扩展范围：**
- 禁止实现 `graph_qa_node` 本体。
- 禁止改置信度阈值默认值。

---

## Task T05 — graph_qa_node / graph_answer_node + 状态字段

**任务名称：** 实现图问答节点写回与状态扩展  

**计划依据：** Plan D12、D14、D15；Spec AC-S2、AC-D1、AC-C1  

**依赖任务：** T02、T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/my_state.py`
2. `代码/Multimodal_RAG/graph/graph_qa_node.py`（新建；同文件含两节点）
3. `代码/Multimodal_RAG/tests/test_graph_qa_node.py`（新建）

**实施内容：**
- 状态新增：`graph_answer`、`graph_evidence`、`citations`、`graph_degraded`（D15）。
- `graph_qa_node`：调用 `get_graph_qa().ask`；成功写 answer/evidence/citations（Citation→dict）/`graph_degraded=False`；异常 → `[graph-degraded] reason=ask_failed` + `graph_degraded=True`，不抛穿（D12）。
- `graph_answer_node`：① AIMessage；② `final_response`；③ `citations`；④ `context_retrieved` docs 形态 `category="graph"`（D14）。
- 单测：Fake 成功含 graph citation；Fake 抛错 degraded=True 且不抛；AST 禁 neo4j。

**完成标准：**
- 节点单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_graph_qa_node.py -q
```

**禁止扩展范围：**
- 禁止改 `qa_graph` 边（留给 T06）。
- 禁止取消人审相关字段默认语义。

---

## Task T06 — qa_graph 挂载节点与条件边

**任务名称：** 将图节点挂入主编排并接到评估/人审合流  

**计划依据：** Plan D13、D17、Q8；Spec AC-S2、AC-P1  

**依赖任务：** T04、T05  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/qa_graph.py`
2. `代码/Multimodal_RAG/tests/test_graph_qa_wire.py`（新建）

**实施内容：**
- `add_node("graph_qa_node", wrap_node(...))`；`add_node("graph_answer_node", wrap_node(...))`（D13）。
- 条件边：`graph_degraded is True` → `first_chatbot`；否则 → `graph_answer_node`。
- `graph_answer_node` → `route_evaluate_node`（映射同 `third_chatbot`）；**不**删 `interrupt_before`/`human_approval`；**不**改 0.7。
- 源码门禁：含 `graph_qa_node`、`graph_answer_node`、`wrap_node("graph_qa_node"`、`route_evaluate_node`；`interrupt_before`+`human_approval` 仍在。

**完成标准：**
- 挂载门禁测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_graph_qa_wire.py -q
```

**禁止扩展范围：**
- 禁止并行 fan-out 边。
- 禁止图路径直连 `END` 跳过评估/人审。
- 禁止改 Registry 默认 ID。

---

## Task T07 — CONFIG 文档化 GRAPHRAG_ENABLED

**任务名称：** 文档化图融合开关与降级语义  

**计划依据：** Plan D18、D2；Spec AC-G1  

**依赖任务：** T01  

**允许修改的文件：**
1. `docs/CONFIG.md`
2. `代码/Multimodal_RAG/.env.example`
3. `代码/Multimodal_RAG/tests/test_graph_config_doc.py`（新建）

**实施内容：**
- 文档化 `GRAPHRAG_ENABLED` 默认 false、意图分流、`[graph-config]`/`[graph-degraded]`、硬门禁=Fake、本迭代无 Neo4j 入库。
- `.env.example` 注释占位一行即可。
- **不**添加 `NEO4J_*` 必填项。
- 文档 rg 单测。

**完成标准：**
- 文档门禁绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_graph_config_doc.py -q
```

**禁止扩展范围：**
- 禁止改其它配置语义。
- 禁止引入成本看板文档作为本任务范围。

---

## Task T08 — 并存门禁与全量回归

**任务名称：** AC-P1/P2 门禁 + 组合断言 + 全量 pytest  

**计划依据：** Plan D19、D20、D22、§8 DoD；Spec AC-P1、AC-P2、AC-G2  

**依赖任务：** T02、T06、T07  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_graph_coexist_gates.py`（新建）
2. `代码/Multimodal_RAG/tests/test_graph_ac_combo.py`（新建）

**实施内容：**
- 并存（D20 全部断言）：`interrupt_before`+`human_approval`；`assert_readable_path`；`admit_or_reject`；`run_tool`；`submit_job`；`MW_TENANT_REQUIRED`；`0.7`；`retrieve_with_rewrite_rerank` **与** `eval/golden_set.json` 均存在。
- combo：默认开关 false 时 multi_hop→first_chatbot；Fake ready 时可路由 graph_qa_node；citations 模块可区分 vector/graph；**不**编写 AC-C2 并行失败用例（D22）。
- 全量 `pytest`；失败仅在本清单允许文件内修，否则停并上报。

**完成标准：**
- 门禁绿；全量 pytest 绿；DoD 可勾。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_graph_coexist_gates.py tests/test_graph_ac_combo.py -q && python -m pytest -q
```

**禁止扩展范围：**
- 禁止实网 Neo4j 冒烟作硬门禁。
- 禁止削弱 Jail/限流/人审/Egress/黄金集。
- 禁止无关重构。

---

## 任务总表

| Task | 名称摘要 | 依赖 | 主 AC |
|------|----------|------|-------|
| T01 | Settings 开关 | — | G1 |
| T02 | Citations | — | C1 |
| T03 | GraphQA Port | — | S2/D1/G2 |
| T04 | Intent 分流 | T01,T03 | S1–S3/D1 |
| T05 | 图节点+状态 | T02,T03 | S2/D1/C1 |
| T06 | qa_graph 挂载 | T04,T05 | S2/P1 |
| T07 | CONFIG | T01 | G1 |
| T08 | 并存+全量 | T02,T06,T07 | P1–P2、DoD |

| Spec AC | 覆盖 Task |
|---------|-----------|
| AC-S1 | T04、T08 |
| AC-S2 | T03–T06、T08 |
| AC-S3 | T04 |
| AC-D1 | T03–T06 |
| AC-C1 | T02、T05 |
| AC-C2 | **N/A**（不拆实现任务） |
| AC-G1 | T01、T07 |
| AC-G2 | T03、T08 |
| AC-P1 | T06、T08 |
| AC-P2 | T08 |

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 按 Plan v1.0.1 P1–P7 拆 T01–T08；每任务 ≤3 文件 |
| 1.0.1 | 2026-12-14 | 三项检查：锁死 T03 NullGraphQA.ask 唯一行为 |
| 1.0.2 | 2026-12-14 | T04：表断言测并入允许文件（吸收 multi_hop 键更新） |

---

## 三项检查结论（v1.0.1）

| # | 检查 | 结果 |
|---|------|------|
| 1 | 每项含计划依据 / 依赖 / 文件范围 / 完成标准 / 验证命令 | **通过**（T01–T08 均齐；另有任务名称、实施内容、禁止扩展） |
| 2 | 依赖有向无环 | **通过**（见下 DAG） |
| 3 | 技术方案可追溯 Spec/Plan | **通过**（修 T03 软分叉后；AC-C2=N/A 未拆实现） |

```
T01 ──┬──► T04 ──┐
      │          ├──► T06 ──┐
T03 ──┴──► T05 ──┘          ├──► T08
T02 ──────► T05             │
T01 ──► T07 ────────────────┘
T02 ─────────────────────────► T08
```

---

**下一步（SDD）：** Implement / Validate **Pass** — `docs/VALIDATE-graphrag-mainpath-fusion.md`。
