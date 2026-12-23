# Validate：黄金集回归 CI；检索重排与改写

| 项 | 内容 |
|----|------|
| 报告 ID | VALIDATE-GOLDEN-EVAL-RERANK-REWRITE-001 |
| 日期 | 2026-12-14 |
| Spec | `docs/spec-golden-eval-rerank-rewrite.md` **v1.1.0（Clarified）** |
| Plan | `docs/plan-golden-eval-rerank-rewrite.md` **v1.0.1（Locked）** |
| Tasks | `docs/tasks-golden-eval-rerank-rewrite.md` **v1.0.0** |
| 结果 | **Pass** |

## 证据

| 命令 | 结果 |
|------|------|
| `pytest tests/test_settings_retr.py -q`（T01） | 3 passed |
| `pytest tests/test_golden_eval_offline.py -q`（T02） | 3 passed |
| `pytest tests/test_query_rewrite.py -q`（T03） | 3 passed |
| `pytest tests/test_retriever_rerank.py -q`（T04） | 3 passed |
| `pytest tests/test_retr_pipeline.py -q`（T05） | 3 passed |
| `pytest tests/test_retr_node_wire.py -q`（T06） | 2 passed |
| `pytest tests/test_retr_config_doc.py -q`（T07） | 2 passed |
| `pytest tests/test_retr_coexist_gates.py tests/test_retr_ac_combo.py -q`（T08） | 9 passed |
| `pytest -q` 全量 | **348 passed** |

## Implement 中修正

| 分类 | 说明 | 处置 |
|------|------|------|
| 纯编码 | T02 源码门禁用字符串 `pymilvus` 误匹配注释 | 改为 AST import 检查 |

## AC 摘要

| AC | 证据 |
|----|------|
| C1 | Settings + CONFIG / `.env.example` + `test_retr_config_doc` |
| G1–G4 | `eval/golden_set.json`（5）+ `test_golden_eval_offline` Fake 硬门禁 |
| R1–R3 | `query_rewrite` + pipeline 单测；故障 `[retr-rewrite]` |
| K1–K3 | `Hit` dataclass + `rerank`；故障 `[retr-rerank]` |
| 挂载 | `retriever_node` → `retrieve_with_rewrite_rerank`；`limit=retr_top_k`；D24 未改 `search_context` |
| P1–P2 | `test_retr_coexist_gates` + `test_retr_ac_combo` |

## DoD

- [x] T01–T08 验证命令通过  
- [x] 全量 pytest 绿  
- [x] 未削弱 Jail / Filter / 人审 0.7 / 限流 admit / Egress / Registry / Worker / 租户中间件  
