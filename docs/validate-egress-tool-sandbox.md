# Validate 摘要 — SPEC-EGRESS-TOOL-SANDBOX-001

| 项 | 内容 |
|----|------|
| 完整报告 | `docs/VALIDATE-REPORT-EGRESS-TOOL-SANDBOX.md` |
| 判定 | **Conditional Pass** |
| 全量 pytest | **242 passed**（2026-12-14） |
| Spec Fail | 无 |
| 条件项 | 实网智谱 / 实机双入口冒烟非硬门禁 |
| 工具链 | ruff/mypy **SKIP**；前端 lint/Vitest/build/e2e **N/A** |
| 合入 | 建议合入；部署须配置 `EGRESS_ALLOWLIST` |
