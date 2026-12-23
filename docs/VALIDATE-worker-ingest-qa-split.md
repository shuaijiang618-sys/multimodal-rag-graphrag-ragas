# Validate：建库 / 问答 Worker 拆分

| 项 | 内容 |
|----|------|
| 报告 ID | VALIDATE-WORKER-INGEST-QA-SPLIT-001 |
| 日期 | 2026-12-14 |
| Spec | `docs/spec-worker-ingest-qa-split.md` v1.1.0 |
| Plan | `docs/plan-worker-ingest-qa-split.md` **v1.0.2** |
| Tasks | `docs/tasks-worker-ingest-qa-split.md` **v1.0.1** |
| 结果 | **Pass** |

## 证据

| 命令 | 结果 |
|------|------|
| `pytest tests/test_settings_ingest.py` | 3 passed |
| `pytest tests/test_ingest_job_lifecycle.py tests/test_ingest_job_bounds.py` | 9 passed |
| `pytest tests/test_ingest_main_wire.py` | 1 passed |
| `pytest tests/test_ingest_config_doc.py` | 2 passed |
| `pytest tests/test_ingest_isolation_gates.py tests/test_ingest_coexist_gates.py` | 5 passed |
| `pytest -q`（全量） | **295 passed** |

## Implement 中设计修正

| 分类 | 说明 | 处置 |
|------|------|------|
| 设计问题 | `assert_readable_path` 仅接受文件，不能直接校验 `md_dir` 目录 | Plan → **v1.0.2**（D17）；Tasks → **v1.0.1**；再实现 |

## AC 覆盖摘要

J1–J4 / W1–W3 / I1–I2 / C1–C2 / F1 / P1–P2：单测或源码/文档门禁均有证据（见上）。
