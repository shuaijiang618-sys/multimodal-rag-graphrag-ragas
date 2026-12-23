# Validate：Langfuse 成本/质量看板与反馈闭环

| 项 | 内容 |
|----|------|
| 报告 ID | VALIDATE-OBS-LANGFUSE-COST-QUALITY-FEEDBACK-001 |
| 日期 | 2026-12-14 |
| Spec | `docs/spec-langfuse-cost-quality-feedback.md` **v1.1.0** |
| Plan | `docs/plan-langfuse-cost-quality-feedback.md` **v1.0.1** |
| Tasks | `docs/tasks-langfuse-cost-quality-feedback.md` **v1.0.1** |
| 结果 | **Pass** |

## 证据

| 命令 | 结果 |
|------|------|
| T01–T05 / T06 相关单测 | 24 passed（obs 套件） |
| `pytest -q` 全量 | **398 passed** |

## Implement 中修正

| 分类 | 说明 | 处置 |
|------|------|------|
| 纯编码 | T04 导入 `qa_graph` 触发缺 `ragas` | 测试内 stub ragas/evaluate 后再调用 `human_approval` |

## AC 摘要

| AC | 证据 |
|----|------|
| U1/U2 | `extract_token_usage` + `invoke_llm_resilient` 挂载 |
| Q1 | `evaluation_score` + `quality_below_threshold` |
| F1 | `human_approval` → `record_human_feedback` / `recorder.feedbacks` |
| D1 | CONFIG 看板小节 + `.env.example` 注释 |
| G1 | Fake/MemoryRecorder；禁 `client.score`；测试 AST 禁 `import langfuse` |
| P1/P2 | 并存门禁 |

## DoD

- [x] T01–T06 验证通过  
- [x] 全量 pytest 绿  
- [x] 无 cost_usd / BI 页 / Prompt A/B  
