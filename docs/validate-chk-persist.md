# Validate：持久化 Checkpointer（SPEC-CHK-PERSIST-001）

日期：2026-12-13  
完整报告：`docs/VALIDATE-REPORT-CHK-PERSIST.md`

## 自动化结果

| 检查 | 结果 |
|------|------|
| `python scripts/check_config_hygiene.py` | **PASS** |
| `pytest tests/`（全量） | **PASS 107** |
| 本能力相关（`-k checkpointer`） | **PASS 26** |
| `mypy utils/checkpointer_factory.py utils/settings.py --ignore-missing-imports` | **PASS** |
| `ruff check …` | **SKIP**（未安装） |
| 前端 lint / Vitest / build / E2E | **N/A**（无前端工程） |

## 合并决议

**Conditional Pass — 建议合入。**  
主 AC（C1–C4、H1–H4、S1–S3、P1–P2）在 DurableFake/Settings 门禁下通过。  
条件项：真实 Postgres 进程重启人审恢复、PG advisory 集成断言、双入口实机 E2E → 回 **Implement**/人工；**不回** Clarify/Plan/Tasks。

## 人工清单（上线前）

- [ ] `CHECKPOINT_BACKEND=postgres` + 真实 URI：进入人审 → 重启进程 → 同 thread 恢复
- [ ] CLI 与 Gradio 各跑一次上述恢复
- [ ] 确认 memory 模式文档警告可见
- [ ] CI：安装 ruff

## 分类纪要

| 现象 | 分类 | 处理 |
|------|------|------|
| 实库/实进程未冒烟 | DoD（Plan D18） | 非硬门禁；人工清单 |
| 研究型清单（去重/多轮） | 超出本 Spec | §4 N/A |
| ruff 未装 | 工程环境 | SKIP |

未发现需回 Clarify / 改 Plan / 改 Tasks 的阻塞项。
