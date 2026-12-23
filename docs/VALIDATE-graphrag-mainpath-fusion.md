# Validate：GraphRAG 与主路径融合

| 项 | 内容 |
|----|------|
| 报告 ID | VALIDATE-GRAPHRAG-MAINPATH-FUSION-001 |
| 日期 | 2026-12-14 |
| Spec | `docs/spec-graphrag-mainpath-fusion.md` **v1.1.0（Clarified）** |
| Plan | `docs/plan-graphrag-mainpath-fusion.md` **v1.0.1（Locked）** |
| Tasks | `docs/tasks-graphrag-mainpath-fusion.md` **v1.0.2** |
| 结果 | **Pass** |

## 证据

| 命令 | 结果 |
|------|------|
| `pytest tests/test_settings_graphrag.py -q`（T01） | passed |
| `pytest tests/test_citations.py -q`（T02） | passed |
| `pytest tests/test_graph_qa_port.py -q`（T03） | passed |
| `pytest tests/test_intent_route_table.py …`（T04） | passed |
| `pytest tests/test_graph_qa_node.py -q`（T05） | passed |
| `pytest tests/test_graph_qa_wire.py -q`（T06） | passed |
| `pytest tests/test_graph_config_doc.py -q`（T07） | passed |
| `pytest tests/test_graph_coexist_gates.py tests/test_graph_ac_combo.py -q`（T08） | passed |
| `pytest -q` 全量 | **376 passed** |

## Implement 中修正

| 分类 | 说明 | 处置 |
|------|------|------|
| 拆分 | 既有 `test_intent_route_table` 与新增 `multi_hop` 键冲突；T04 原第三文件不够 | Tasks **v1.0.2**：表测并入 T04 允许文件；删除重复 `test_graph_intent_route.py` |

## AC 摘要

| AC | 证据 |
|----|------|
| S1 | 默认/false → `multi_hop`→`first_chatbot` |
| S2 | true+Fake ready → `graph_qa_node` + graph citations |
| S3 | `kb_qa`→`first_chatbot` |
| D1 | not_ready / ask_failed → `[graph-degraded]` → 向量路径 |
| C1 | `Citation` 三字段单测 |
| C2 | **N/A** |
| G1 | Settings + CONFIG / `.env.example` |
| G2 | Fake + AST 禁 neo4j |
| P1/P2 | 并存门禁 |

## DoD

- [x] T01–T08 验证通过  
- [x] 全量 pytest 绿  
- [x] 未削弱 Jail / 人审 0.7 / 限流 / Egress / 黄金集  
