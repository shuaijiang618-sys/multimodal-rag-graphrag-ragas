# Validate：路径 Jail + Filter（SPEC-SEC-JAIL-FILTER-001）

日期：2026-03-13  
完整报告：`docs/VALIDATE-REPORT-SEC-JAIL-FILTER.md`

## 自动化结果

| 检查 | 结果 |
|------|------|
| `python scripts/check_config_hygiene.py` | **PASS** |
| `pytest tests/`（全量） | **PASS 55** |
| 本能力相关单测子集 | **PASS 39** |
| `mypy utils/path_jail.py utils/filter_safety.py utils/settings.py --ignore-missing-imports` | **PASS** |
| `ruff check …` | **SKIP**（未安装） |
| 前端 lint / Vitest / build / E2E | **N/A**（无前端工程） |

## 合并决议

**Conditional Pass — 建议合入。**  
无 Spec Fail。条件项（真实双用户 Milvus、Gradio 实机越界）回 **Implement** 补测，不回 Clarify/Plan/Tasks。

## 人工清单（上线前建议）

- [ ] Gradio：上传后确认落在 `RAG_UPLOAD_DIR`/`RAG_IMAGES_DIR`；故意给根外路径应见「路径不允许或无法读取」
- [ ] 双用户：合法 user 上下文检索不应看到他户正文；非法/`""` user 应硬失败
- [ ] CI：安装 ruff 并接入 hygiene + pytest

## 分类纪要（Implement → Validate）

| 现象 | 分类 | 处理 |
|------|------|------|
| `workflow`/`workflow_gradio` 全量 import 缺 `ragas` | 环境限制 | Validate 用源码审查 + 单测；不改 Spec |
| pytest-asyncio 未装导致异步测 skip | 纯编码 | 改 `asyncio.run` |
| hygiene 误伤测试里的 `f'user ==` 断言串 | 纯编码 | hygiene 跳过 `tests/` |
| 研究型清单（中断/去重/冲突等） | 超出本 Spec | 报告 §4 标 N/A |

未发现需回 Clarify / 改 Plan / 改 Tasks 的阻塞项。
