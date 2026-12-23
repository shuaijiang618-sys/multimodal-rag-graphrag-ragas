# 验证报告 — SPEC-SEC-JAIL-FILTER-001（路径 Jail + Milvus Filter 参数化）

| 项 | 内容 |
|----|------|
| Spec | `docs/spec-path-jail-milvus-filter.md` **v1.1.0**（Clarified） |
| Plan | `docs/plan-path-jail-milvus-filter.md` **v1.1.0**（Locked） |
| Tasks | `docs/tasks-path-jail-milvus-filter.md` **v1.0.0**（T01–T13） |
| 验证日期 | 2026-03-13 |
| 验证人 | AI Implement + 自动化执行（本报告含人工审查结论栏） |
| 范围声明 | **仅验收本 Spec**；「多轮研究 / 资料去重 / 证据冲突 / 中断恢复」等属其它能力线，见 §4 N/A |

---

## 1. 结论摘要

| 判定 | 说明 |
|------|------|
| **规格符合性** | **有条件通过（Conditional Pass）** |
| 自动化核心门禁 | hygiene ✅ · pytest **55 passed**（含本能力 + cfg-ext 既有）· 本能力相关 **39** 条全绿 |
| 阻塞合入项 | **无** Spec 级 Fail |
| 工具链缺口 | **ruff 未安装**（SKIP）；**无前端工程**（lint/Vitest/build/e2e = N/A）；mypy 对 `path_jail`/`filter_safety`/`settings` **PASS** |

**合入建议：** 安全能力可按 Conditional Pass 合入；上线前建议补跑 Gradio 实机上传越界路径与真实多用户上下文隔离（见 §7）。条件通过项**不回 Clarify/Plan/Tasks**。

---

## 2. 全量自动化与工具链结果

| 检查项 | 命令 / 范围 | 结果 | 备注 |
|--------|-------------|------|------|
| Filter/路径卫生 | `python scripts/check_config_hygiene.py` | **PASS** (exit 0) | 含 D24：禁业务手写 `f'user ==` |
| 后端 pytest（全量 tests/） | `python -m pytest tests/ -q` | **PASS** **55 passed** | 含 jail/filter + cfg-ext |
| 后端 pytest（本能力子集） | path_jail / image_to_base64_jail / filter_safety / search_context_filter / retriever_no_user_filter / sec_combo / filter_hygiene / settings_allowed_roots | **PASS** **39 passed** | 验收主证据 |
| 后端 ruff | `ruff check …` | **SKIP** | 环境未安装 ruff |
| 后端 mypy | `mypy utils/path_jail.py utils/filter_safety.py utils/settings.py --ignore-missing-imports` | **PASS** | Success: no issues |
| 前端 lint | — | **N/A** | 无独立前端包（Gradio 内嵌） |
| 前端 Vitest | — | **N/A** | 无 `package.json` / Vitest |
| 前端 build | — | **N/A** | 同上 |
| 端到端 E2E（浏览器） | — | **N/A / 未跑** | 无 Playwright；Gradio 实机见人工清单 |

---

## 3. Spec 验收表（逐条 AC）

图例：✅ 通过 · ⚠️ 条件通过 · ❌ 未通过 · — 不适用

### 3.1 路径 Jail

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-J1** 合法路径可读 | `utils/path_jail.py` `assert_readable_path`；`utils/embeddings_utils.py` `image_to_base64` | `test_j1_in_root_readable`；`test_in_root_encodes` | ✅ | ✅ 根内文件可读并可编码；未误杀。 |
| **AC-J2** `..` 逃逸拒绝 | `path_jail` resolve + `is_relative_to` | `test_j2_dotdot_escape` | ✅ | ✅ `code=outside_root`；错误串无文件正文。 |
| **AC-J3** 根外绝对路径拒绝 | 同上 | `test_j3_absolute_outside` | ✅ | ✅ |
| **AC-J4** 空根禁止读盘 | `get_allowed_read_roots` / Settings `allowed_read_root_paths` | `test_j4_empty_roots`；`test_all_empty_roots` | ✅ | ✅ `code=roots_empty`；文案「允许读路径根未配置」。 |
| **AC-J5** 拒读不泄正文 | `PathJailError` 固定文案；单测 sentinel | `test_j5_no_body_in_error_or_log` | ✅ | ✅ 错误与 caplog 无 sentinel 正文。 |

### 3.2 向量库过滤

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-F1** 合法用户可过滤 | `utils/filter_safety.py`；`graph/tools.py` `build_user_eq_filter` | `test_valid_user_passes_expr`（mock 断言 `expr=user == "Alice"`） | ✅ | ⚠️ **条件通过**：expr 绑定已证；**未对真实 Milvus 双用户数据做集成隔离断言**。消条件 → Implement 补集成测。 |
| **AC-F2** 注入不能变全库 | `validate_user_id` 白名单；tools 先校验再 search | `test_injection_does_not_search`；`test_filter_safety` 参数化 | ✅ | ✅ 非法串不调用 `hybrid_search`；硬失败。 |
| **AC-F3** 空标识不全库 | `search_context` 强制 `build_user_eq_filter`；禁空 expr | `test_empty_user_does_not_search` | ✅ | ✅ `FilterValidationError`；无 `filter_expr=''` 路径。 |
| **AC-F4** 提示可区分不泄密 | `FilterValidationError.user_message`；`search_node` 捕获 | `test_invalid_ids`（无他户 sentinel）；search_node 源码审查 | ✅ | ✅ 文案「过滤条件非法或用户标识无效」。 |
| **AC-F5** 知识库主检索保持 | `milvus_db/db_retriever.py` `filter_expr = None` | `test_hybrid_search_has_no_user_filter` | ✅ | ✅ 无强制 user 过滤；未改 top_k。 |

### 3.3 综合

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-C1** 问答不能读越界敏感文件 | `image_to_base64` jail；`workflow.py` / `workflow_gradio.py` 捕获 | `test_outside_raises_no_success`；workflow 源码含 `PathJailError` | ✅（单测） | ⚠️ **条件通过**：编码点与 CLI 路径已挡；**Gradio 实机上传越界 E2E 未跑**（环境缺 ragas 致全量 import 受限）。消条件 → Implement/人工 Gradio。 |
| **AC-C2** 两类防护同时有效 | `path_jail` + `filter_safety` 独立 | `test_c2_both_protections` | ✅ | ✅ 同测内两类错误均发生。 |

### 3.4 边界与异常（挂钩）

| ID | 自动化/证据 | 结论 |
|----|-------------|------|
| B-1 not_found | `test_not_found_in_root` | ✅ |
| B-2 目录 | `test_b2_directory_rejected` | ✅ |
| B-3 symlink | `test_b3_symlink_escape` | ✅ |
| B-4 空白 user | `test_filter_safety` / F3 | ✅ |
| B-5 超长 | `test_invalid_ids` len>64 | ✅ |
| B-6 filename | CONFIG §1.1 声明本迭代不改 | ✅（文档） |
| B-7 相对根 | `test_b7_relative_*` | ✅ |
| E-1/E-2 | outside_root / roots_empty | ✅ |
| E-3 硬失败 | FilterValidationError | ✅ |
| E-4 不无过滤重试 | `test_query_failure_no_unfiltered_retry` | ✅ |
| E-5 permission | `test_e5_permission` | ✅ |

---

## 4. 用户清单交叉检查（相对本 Spec）

| 检查主题 | 与本 Spec 关系 | 结果 | 说明 |
|----------|----------------|------|------|
| 任务中断 / 恢复 | **超出本 Spec**（LangGraph 人审） | — N/A | 未纳入本次 Jail/Filter 验收；另开 Spec。 |
| 证据不足 | 本 Spec 无「研究证据」 | — N/A | 对应形态：空根 / 非法 user → 明确失败码与文案。 |
| 资料冲突 / 去重 | Out-of-Scope | — N/A | |
| 多轮研究 | Out-of-Scope | — N/A | |
| 计划修改留痕 | 过程文档 | ✅ | Plan v1.0→1.1；Spec Clarify Q1–Q5；本报告 |
| 证据追溯 | AC→文件→测试 | ✅ | 见 §3 |
| 冲突处理 | Plan Locked | ✅ | Validate 未发现 Spec/Plan 新冲突 |
| 并发限制 / 循环上限 | Out-of-Scope | — N/A | 未改 top_k / 评估阈值 |
| 过程留痕 | 文档链 | ✅ | Spec → Plan → Tasks → Implement → Validate |
| 安全控制（路径/过滤） | **本 Spec 核心** | ✅ / ⚠️ | 见 AC-J/F/C；实网多用户与 Gradio E2E 条件通过 |
| 报告生成条件 | Out-of-Scope | — N/A | |
| 状态转移 | 非本 Spec 状态机 | — N/A | 安全失败为异常短路，非业务状态机转移 |
| 报告生成 | Out-of-Scope | — N/A | |

**未通过且需退阶段的项：** 无 Spec Fail。  
**条件通过项退阶建议：** **Implement**（补集成/E2E），**不回** Clarify / Plan / Tasks。

---

## 5. 人工审查专项

| 审查点 | 结论 | 备注 |
|--------|------|------|
| 安全：路径 Jail | ✅ | resolve + 相对允许根；symlink 最终路径；空根拒绝 |
| 安全：过滤参数化 | ✅ | 白名单 + 唯一 `build_user_eq_filter`；tools 无手写拼接；hygiene 门禁 |
| 安全：失败不降级全库 | ✅ | 空 user / 注入 / 查询失败均不 `expr=""` 重试 |
| Gradio 上传落盘 | ✅（源码） | `_stage_upload_into_allowed_dir` → `upload_dir_path`；⚠️ 实机未跑 |
| 状态转移 | — | 非本 Spec |
| 并发边界 | — | 非本 Spec；未引入新并发原语 |
| 循环上限 | — | 非本 Spec |
| 报告生成 | — | 非本 Spec |

静态探针（Validate 当日）：`tools` 无 `f'user ==`；`path_jail` 含全部 `code`；`image_to_base64`/`workflow` 挂钩存在 → `MANUAL_SEC_REVIEW_STATIC_OK`。

---

## 6. 合并记录

| 字段 | 内容 |
|------|------|
| 变更集主题 | P0：路径 Jail + Milvus 用户过滤参数化（安全） |
| 主要路径 | `utils/path_jail.py`、`utils/filter_safety.py`、`utils/settings.py`、`utils/embeddings_utils.py`、`graph/tools.py`、`graph/search_node.py`、`graph/workflow.py`、`graph/workflow_gradio.py`、`milvus_db/db_operator.py`、`scripts/check_config_hygiene.py`、`docs/CONFIG.md`、`.env.example`、`tests/test_*jail*` / `*filter*` |
| 对应 Tasks | T01–T13 |
| 验证门禁 | hygiene ✅ · pytest 55 ✅ · mypy(path_jail/filter_safety/settings) ✅ · ruff SKIP · 前端 N/A |
| 合并决议 | **建议合并（Conditional Pass）**；合并后跟进：Gradio 实机越界读、真实双用户上下文隔离、CI 安装 ruff |
| 回退指引 | 拒绝条件通过时：保持分支，回 **Implement** 补 §7 项；无需改 Spec/Plan |

---

## 7. 未通过 / 条件通过 → 退阶矩阵

| 项 | 状态 | 退回阶段 | 待改文档/产物 |
|----|------|----------|----------------|
| AC-F1 真实双用户 Milvus 隔离 | ⚠️ | **Implement** | 可增集成测；**不改** Spec/Plan |
| AC-C1 Gradio 实机越界 | ⚠️ | **Implement** 或人工 | 人工 Gradio；或补 E2E（需 ragas 等依赖可用） |
| ruff 全量 | SKIP | 工程环境 | 安装 ruff 后纳入 CI；可选补 Tasks |
| 前端 Vitest/build/e2e | N/A | — | 无前端工程；不退阶段 |
| 中断恢复 / 资料冲突 / 去重 / 多轮研究 | N/A | — | 其它 Spec；不退本规格 |
| Spec 级 Fail | 无 | — | — |

---

## 8. 检查清单（用户要求项对照）

| 检查 | 结果 |
|------|------|
| 是否检查任务中断、恢复、证据不足、资料冲突、并发限制、循环上限和过程留痕 | **已检查**：前六项对本 Spec 为 N/A 并记入 §4；过程留痕 ✅ |
| 未通过项是否明确标注退回阶段和待修改文档 | **是**：§7；本轮无 Fail，仅 ⚠️→Implement |
| 验收表是否为每条 AC 填写实现文件、测试名称、运行结果和人工审查结论 | **是**：§3 |
| 后端 pytest、ruff、mypy，前端 lint、Vitest、build 和 E2E 是否全部有结果记录 | **是**：§2（ruff=SKIP；前端四项=N/A） |

---

## 9. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-03-13 | 首版 Validate + 合并记录；对照 Spec v1.1.0 全 AC |

---

**签署栏（人工）**

| 角色 | 姓名 | 日期 | 意见 |
|------|------|------|------|
| 实现方 | AI | 2026-03-13 | Conditional Pass，建议合入 |
| 审查方 | （待填） | | |
