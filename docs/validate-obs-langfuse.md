# Validate：Langfuse 基础 Trace（SPEC-OBS-LANGFUSE-001）

日期：2026-12-13  
完整报告：`docs/VALIDATE-REPORT-OBS-LANGFUSE.md`

## 自动化结果

| 检查 | 结果 |
|------|------|
| `python scripts/check_config_hygiene.py` | **PASS** |
| `pytest tests/`（全量） | **PASS 81** |
| 本能力相关单测子集（`-k langfuse`） | **PASS 26** |
| `mypy utils/langfuse_tracing.py utils/settings.py --ignore-missing-imports` | **PASS** |
| `ruff check …` | **SKIP**（未安装） |
| 前端 lint / Vitest / build / E2E | **N/A**（无前端工程） |

## 合并决议

**Conditional Pass — 建议合入。**  
主 AC（T1–T5、S1–S3、P1–P3）mock 全绿。  
**Fail：** Spec/Plan **B-1**（仅图像须在 `process_input` span 写入 `input_type=only_image`）— Tasks 漏拆、实现未写属性 → 退回 **Tasks → Implement**；**不改** Spec/Plan。

## 人工清单（上线前建议）

- [ ] 补 Tasks + 实现：双端 `process_input` `set_span_attributes({"input_type": …})` + 单测
- [ ] Langfuse Cloud：开启密钥后跑一次问答，确认 UI 可见 `qa_request` 与主路径 span
- [ ] 人审中断恢复：同 `thread_id` 再进，确认新 trace + 同 session 可关联
- [ ] CI：安装 ruff；保留 hygiene + pytest

## 分类纪要（Validate）

| 现象 | 分类 | 处理 |
|------|------|------|
| B-1 span 缺 `input_type` | **拆分问题** | 回 **Tasks** 增补 → Implement；Plan 已正确 |
| 真实 Cloud 未冒烟 | 环境/DoD（D17） | 非硬门禁；人工清单 |
| 研究型清单（去重/冲突/多轮） | 超出本 Spec | 报告 §4 标 N/A |
| ruff 未装 | 工程环境 | SKIP，记入 §2 |

未发现需回 **Clarify** 或改 **Plan** 的阻塞项。
