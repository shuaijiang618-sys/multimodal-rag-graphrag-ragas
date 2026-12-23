# Validate：API 限流与背压；关键依赖超时/重试

| 项 | 内容 |
|----|------|
| 报告 ID | VALIDATE-RATE-RESILIENCE-001 |
| 日期 | 2026-12-14 |
| Spec | `docs/spec-rate-limit-resilience.md` **v1.1.0（Clarified）** |
| Plan | `docs/plan-rate-limit-resilience.md` **v1.0.2（Locked）** |
| Tasks | `docs/tasks-rate-limit-resilience.md` **v1.0.2** |
| 结果 | **Pass**（AC-G3 = N/A，与 Clarify Q3 / Plan D11 一致） |

## 证据

| 命令 | 结果 |
|------|------|
| `pytest tests/test_settings_rate_resilience.py tests/test_qa_entry.py tests/test_resilient_call.py tests/test_invoke_llm_resilient.py tests/test_rate_*.py -q` | **29 passed** |
| `pytest -q` 全量 | **398 passed** |

## AC 逐条取证

| Spec AC | Plan | 证据 | 结论 |
|---------|------|------|------|
| **AC-G1** | 全局并发满则拒绝 | `test_qa_entry`（占满/限流跳过 runner） | ✅ |
| **AC-G2** | 固定过载文案 | `test_admit_or_reject_overload` / `test_rate_limit_skips_runner` | ✅ |
| **AC-G3** | 有界等待 | Clarify Q3 / Plan D11：**本迭代 N/A（立即拒绝）** | **N/A** |
| **AC-U1** | 单用户超速率 | `test_qa_entry` 用户窗口限流 | ✅ |
| **AC-U2** | 用户隔离 | Admission 按 user 分桶（qa_entry 双用户场景） | ✅ |
| **AC-T1** | LLM 超时 | `test_resilient_call` / `test_invoke_llm_resilient` | ✅ |
| **AC-T2** | 嵌入超时/无无限 sleep | `test_rate_embeddings_resilient` | ✅ |
| **AC-T3** | Milvus resilient | `test_rate_milvus_web_resilient` | ✅ |
| **AC-T4** | 联网 resilient | 同上 | ✅ |
| **AC-R1** | 重试有界 | `test_429_retries_bounded` / `test_invoke_429_retries` | ✅ |
| **AC-R2** | 401 不盲目重试 | `test_401_no_blind_retry` | ✅ |
| **AC-R3** | 降级文案安全 | `test_rate_ac_combo`（无密钥子串） | ✅ |
| **AC-C1** | RATE_/DEP_* 外置 | `test_settings_rate_resilience` + CONFIG §1.6 | ✅ |
| **AC-C2** | 非法回退 + 告警 | `test_rate_illegal_fallback` / `test_illegal_config_fallback` | ✅ |
| **AC-S1** | CLI/Gradio 双入口 | `test_rate_cli_entry_wire` / `test_rate_gradio_entry_wire` / `test_rate_dual_entry_gates` | ✅ |
| **AC-P1** | 人审 interrupt 保留 | `test_rate_dual_entry_gates` | ✅ |
| **AC-P2** | 日志/文案无密钥 | `test_overload_message_has_no_secrets` / `test_dep_message_safe` | ✅ |

## 关键挂载（源码门禁）

| 挂载 | 测试 |
|------|------|
| `workflow` → `run_qa_guarded_async` | `test_rate_cli_entry_wire` |
| Gradio → `admit_or_reject` | `test_rate_gradio_entry_wire` |
| chatbot / intent / prepare → `invoke_llm_resilient` | `test_rate_llm_wire_*` |
| tools/search_node → `resilient_call` | `test_rate_milvus_web_resilient` |

## DoD

- [x] 适用 AC 均有自动化或文档 N/A（G3）  
- [x] 全量 pytest 绿  
- [x] 未削弱人审 / Jail / 评估 0.7  

## 说明

本报告为补债 Validate：Implement 早已落地；验证日对相关单测与全量回归复跑取证。
