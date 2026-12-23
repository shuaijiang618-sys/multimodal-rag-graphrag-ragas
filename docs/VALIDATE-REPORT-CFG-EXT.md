# 验证报告 — SPEC-CFG-EXT-001（密钥 / Milvus / 路径配置外置）

| 项 | 内容 |
|----|------|
| Spec | `docs/spec.md` **v1.1.0**（Clarified） |
| Plan | `docs/plan.md` **v1.1.0**（Locked） |
| Tasks | `docs/tasks.md` **v1.0.0**（T01–T19） |
| 验证日期 | 2026-03-13 |
| 验证人 | AI Implement + 静态/自动化执行（本报告含人工审查结论栏） |
| 范围声明 | **仅验收本 Spec**；用户清单中「多轮研究 / 资料去重 / 证据冲突」等属其它能力线，见 §4 N/A |

---

## 1. 结论摘要

| 判定 | 说明 |
|------|------|
| **规格符合性** | **有条件通过（Conditional Pass）** |
| 自动化核心门禁 | hygiene / pytest(16) / smoke(mock) **全部 PASS** |
| 阻塞合入项 | **无** Spec 级 Fail；存在 **条件通过** 项（真实远端 API/Milvus/OCR 未在本机实跑） |
| 工具链缺口 | **ruff 未安装**（记 SKIP）；**无前端工程**（Vitest/build/e2e = N/A）；mypy 对 `settings.py` **PASS** |

**合入建议：** 配置外置代码可按 Conditional Pass 合入教学/内测分支；上线前须补跑 §5「真实环境人工清单」。条件通过项**不回 Clarify/Plan**（需求与设计未变），若要消掉条件标签则回 **Implement** 补真实集成测。

---

## 2. 全量自动化与工具链结果

| 检查项 | 命令 / 范围 | 结果 | 备注 |
|--------|-------------|------|------|
| 配置卫生 | `python scripts/check_config_hygiene.py` | **PASS** (exit 0) | AC-C3 / K4 / M5 / P5 |
| 冒烟（mock） | `SMOKE_MOCK=1 python scripts/smoke_config.py` | **PASS** (exit 0) | AC-C1（Plan 允许 mock） |
| 后端 pytest | `python -m pytest tests/ -q` | **PASS** 16 passed | 见 §3 测试名列 |
| 后端 ruff | `ruff check …` | **SKIP** | 环境未安装 ruff 包 |
| 后端 mypy | `mypy utils/settings.py --ignore-missing-imports` | **PASS** | 仅抽查 Settings 核心 |
| 前端 lint | — | **N/A** | 本仓库无独立前端包（Gradio 内嵌，无 ESLint 工程） |
| 前端 Vitest | — | **N/A** | 无 `package.json` / Vitest |
| 前端 build | — | **N/A** | 同上 |
| 端到端 E2E（浏览器） | — | **N/A / 未跑** | 无 Playwright 等；真实 Gradio E2E 见人工清单 |

---

## 3. Spec 验收表（逐条 AC）

图例：✅ 通过 · ⚠️ 条件通过 · ❌ 未通过 · — 不适用

### 3.1 密钥

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-K1** 外置密钥可支撑成功路径 | `my_llm.py`（`get_llm`/`get_embedding`）；`utils/settings.py`；`scripts/smoke_config.py` | `test_get_llm_builds_with_settings`；smoke 中 mock `ChatOpenAI` | pytest ✅；smoke ✅ | ⚠️ **条件通过**：凭证来自 Settings 已证实；**真实上游 API 调用未在本机执行**。消条件 → 回 **Implement** 加实网冒烟（不改 Spec）。 |
| **AC-K2** 缺密钥则阻断 | `require_llm_keys` / `require_embedding_keys`；`workflow._ensure_qa_config`；`main.py` 启动校验 | `test_require_llm_missing`；`test_get_llm_requires_keys`；`test_require_embedding_*` | ✅ | ✅ 缺省抛 `ConfigMissingError` 且点名环境变量；无源码备用 Key。 |
| **AC-K3** 报错不泄密钥 | `safe_error_message` in `utils/settings.py`；`graph/tools.py` 使用 | `test_safe_error_message_redacts_key` | ✅ | ✅ 含 `api_key=…` 的异常不回显明文。 |
| **AC-K4** 仓内无真实密钥 | `.env.example` 占位；`.gitignore` 含 `.env`；业务 `.py` 无 Key 字面量 | `check_config_hygiene.py` | ✅ | ✅ 模板为 `your-*-api-key`；审查通过。 |

### 3.2 向量库

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-M1** 外置连接指向指定实例 | `milvus_db/collections_operator.py` `get_milvus_client()` | `test_get_milvus_client_passes_settings`；smoke mock 构造参数断言 | ✅ | ⚠️ **条件通过**：构造参数 = Settings 已证实；**未连真实 Milvus 实例 A**。 |
| **AC-M2** 只改配置可切实例 | 无硬编码；重启加载 Settings（D15）；`docs/CONFIG.md` 声明重启 | 单测不同 env 快照 + 工厂参数（同 M1 机制） | ✅（机制） | ⚠️ **条件通过**：逻辑上换 env+重启即换实例；**未做双实例实网切换手工**。附录步骤见 CONFIG。 |
| **AC-M3** 缺连接则阻断 | `require_milvus`；工厂无字面量回退 | `test_require_milvus`；`test_get_milvus_client_requires_config` | ✅ | ✅ 缺 URI/USER/PASSWORD 失败；已无 `39.100`/`password="Milvus"`。 |
| **AC-M4** 连接失败可见且不泄密 | `safe_error_message`；tools/入口捕获 | `test_safe_error_message_redacts_key`（通用） | ✅ | ⚠️ **条件通过**：脱敏与认证失败文案有测；**缺「Milvus 认证失败」专用 mock 用例**。建议回 **Implement** 补 1 条单测（非 Spec 变更）。 |
| **AC-M5** 仓内无真实默认口令/连接 | `collections_operator.py` 已净化；`.env.example` 占位 | `check_config_hygiene.py` | ✅ | ✅ 人工 grep 业务 `.py` 无违规写死连接。 |

### 3.3 路径

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-P1** 按外置路径写盘 | `main.py` 用 `rag_output_path`/`rag_images_path`；smoke 探针写盘 | smoke 写 `smoke_probe.txt`；`test_require_paths_and_resolve` | ✅（探针） | ⚠️ **条件通过**：配置路径可写已证；**完整 PDF→OCR→切分→入库未在本机 E2E**（依赖 OCR/模型）。消条件 → **Implement** 或人工补跑。 |
| **AC-P2** 只改配置换目录 | 同 Settings 路径字段；CONFIG 重启说明 | 路径解析单测 | ✅（机制） | ⚠️ 条件通过：与 M2 相同，依赖重启+换 env；未做双目录实网解析全流程。 |
| **AC-P3** 缺路径则阻断 | `require_paths`；`main.parse_pdf`/`__main__` | `test_require_paths_and_resolve` 的缺失侧 + 手工 `env -u RAG_*` | ✅ | ✅ 提示「缺少路径配置: RAG_OUTPUT_DIR, RAG_IMAGES_DIR」。 |
| **AC-P4** 跨环境可移植 | `PROJECT_ROOT` 相对解析 `settings.resolve_path` | `test_require_paths_and_resolve` | ✅ | ✅ 相对 `output` → 包根绝对路径；不依赖他机盘符。 |
| **AC-P5** 无他人机器绝对路径默认 | `main`/`splitter`/`common_utils` 已清；hygiene | `check_config_hygiene.py` | ✅ | ✅ 无 `E:\my_project` 生效默认。 |

### 3.4 综合

| 验收标准 | 实现证据（文件） | 自动化测试 | 运行结果 | 人工审查结论 |
|----------|------------------|------------|----------|--------------|
| **AC-C1** 三类外置主路径冒烟 | `scripts/smoke_config.py`；CONFIG 附录 | smoke（密钥构造 + Milvus 工厂 + 写盘） | ✅ | ✅ 符合 Plan「可 mock」；真实三联仍建议人工勾选 CONFIG 附录。 |
| **AC-C2** 说明可独立配置 | `docs/CONFIG.md`；`.env.example` | 文档存在性/关键段落 grep | ✅ | ✅ 含变量表、能力→必填、重启、迁移；**文档评审通过**（未另找第三方运维盲测）。 |
| **AC-C3** 仓内扫描门禁 | `scripts/check_config_hygiene.py` | 脚本本身 | ✅ | ✅ Validate **必跑**已执行通过。 |

### 3.5 边界与异常（抽样）

| ID | 自动化/证据 | 结论 |
|----|-------------|------|
| B-1 搜索密钥可缺 | `test_require_search_off_by_default`；`tools.my_search` 开关 | ✅ |
| B-4 strip | `test_strip_whitespace` | ✅ |
| B-5 db_name 可空 | Settings 可选字段；工厂非空才传 | ✅（审查） |
| E-1/E-2/E-3 | require_* 分类错误 | ✅ |
| E-6 无热更新 | CONFIG 声明；`get_settings` lru 缓存 | ✅（审查） |

---

## 4. 用户清单交叉检查（相对本 Spec）

| 检查主题 | 与 SPEC-CFG-EXT-001 关系 | 结果 | 说明 |
|----------|--------------------------|------|------|
| 任务中断 / 恢复 | **超出本 Spec**（属 LangGraph 人审既有能力） | — N/A（本规格） | 工作流仍有 `interrupt_before=['human_approval']`；**未纳入本次配置外置验收**。若要正式验，另开 Spec。 |
| 证据不足 | 本 Spec 无「研究证据」概念 | — N/A | 配置缺失用 `ConfigMissingError` 表达「配置证据不足」。 |
| 资料冲突 / 去重 | Out-of-Scope | — N/A | |
| 多轮研究 | Out-of-Scope | — N/A | |
| 计划修改留痕 | 过程文档 | ✅ | Plan v1.0→1.1 Locked；Spec Clarify §10；validate 本报告 |
| 证据追溯 | AC→文件→测试 | ✅ | 见 §3 表 |
| 冲突处理（设计分叉） | Plan 已 Locked | ✅ | 验证期未发现新的 Spec/Plan 冲突 |
| 并发限制 / 循环上限 | Out-of-Scope（本 Spec） | — N/A | 未改检索 top_k / 评估阈值；不在本次必验集 |
| 过程留痕 | 文档链 | ✅ | constitution → spec → plan → tasks → validate 报告 |
| 安全控制（密钥/路径） | 本 Spec 核心 | ✅ / ⚠️ | 见 AC-K/M/P；真实渗透级测试未做 |
| 报告生成条件 | Out-of-Scope | — N/A | |

**未通过且需退阶段的项：** 无 Spec Fail。  
**条件通过项退阶建议：** 一律 **Implement**（补测），**不回** Clarify / Plan / Tasks（需求与任务拆分仍有效）。

---

## 5. 人工审查专项（本 Spec 相关）

| 审查点 | 结论 | 备注 |
|--------|------|------|
| 状态/入口门禁 | ✅ | 建库 `main`、问答 `_ensure_qa_config` 按能力 require |
| 配置生效边界（重启） | ✅ | 文档明确；无热更新代码路径 |
| 安全：密钥不入库 / 不回显 | ✅ | hygiene + safe_error_message |
| 并发边界 | — | 非本 Spec；未引入新并发原语 |
| 循环上限 | — | 非本 Spec |
| 报告生成 | — | 非本 Spec |

---

## 6. 合并记录

| 字段 | 内容 |
|------|------|
| 变更集主题 | P0：密钥、Milvus 连接、路径全部配置外置 |
| 主要路径 | `代码/Multimodal_RAG/utils/settings.py`、`my_llm.py`、`milvus_db/collections_operator.py`、`main.py`、`graph/workflow*.py`、`scripts/*`、`docs/CONFIG.md` |
| 对应 Tasks | T01–T19（Implement 已执行） |
| 验证门禁 | hygiene ✅ · pytest 16 ✅ · smoke mock ✅ · mypy(settings) ✅ · ruff SKIP |
| 合并决议 | **建议合并（Conditional Pass）**；合并后 issue：实网冒烟（LLM+Milvus+OCR）与 ruff 纳入 CI |
| 回退指引 | 若拒绝条件通过：保持分支，回 **Implement** 补 §3 中 ⚠️ 项测试，无需改 Spec/Plan |

---

## 7. 未通过 / 条件通过 → 退阶矩阵

| 项 | 状态 | 退回阶段 | 待改文档/产物 |
|----|------|----------|----------------|
| AC-K1 实网 API | ⚠️ | Implement | 可增 `scripts/smoke_config.py` 实网模式；无需改 Spec |
| AC-M1/M2 实网 Milvus | ⚠️ | Implement | 同上；CONFIG 附录勾选 |
| AC-M4 Milvus 专用失败单测 | ⚠️ | Implement | `tests/test_milvus_client_factory.py` 增用例 |
| AC-P1/P2 完整 OCR 建库 E2E | ⚠️ | Implement 或人工 | 人工跑 `main.py`；或补集成测 |
| ruff 全量 | SKIP | 工程环境 / Tasks 可选增补 | `docs/tasks.md` 可加 CI 任务（非 Spec） |
| 前端 Vitest/build/e2e | N/A | — | 无前端工程；不退阶段 |
| 中断恢复等研究型清单 | N/A | — | 属其它 Spec；不退本配置规格 |

---

## 8. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-03-13 | 首版 Validate 报告 + 合并记录；对照 Spec v1.1.0 全 AC 表 |

---

**签署栏（人工）**

| 角色 | 姓名 | 日期 | 意见 |
|------|------|------|------|
| 实现方 | AI | 2026-03-13 | Conditional Pass，建议合入 |
| 审查方 | （待填） | | |
