# Validate：配置外置（SPEC-CFG-EXT-001）

日期：2026-03-13  

## 自动化结果

| 检查 | 结果 |
|------|------|
| `python scripts/check_config_hygiene.py` | PASS |
| `pytest tests/test_settings.py tests/test_milvus_client_factory.py tests/test_my_llm_factory.py` | PASS（16） |
| `SMOKE_MOCK=1 python scripts/smoke_config.py` | PASS |

## 人工清单（见 CONFIG.md 附录）

- [ ] 真实环境填好 `.env` 后重启进程做一次建库/问答（可选，mock 冒烟已覆盖构造参数）

## 分类纪要（Implement 过程）

| 现象 | 分类 | 处理 |
|------|------|------|
| `pydantic-settings` 已在 requirements | 无问题 | T01 跳过新增 |
| 本机无 git 仓库致 `git check-ignore` 失败 | 环境限制 | `.gitignore` 已含 `.env` |
| 缺 `pymilvus`/`loguru`/`zhipuai` 导致部分 import 验证失败 | 环境/编码 | 单测改 mock；Zhipu 改为惰性 import |
| `safe_error_message` 误判 unauthorized | 纯编码错误 | 修正匹配顺序后单测绿 |

未发现需回 Clarify / 改 Plan / 改 Tasks 的阻塞项。
