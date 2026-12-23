# 验证报告 — SPEC-REGISTRY-WORKFLOW-UNIFY-001（Registry + 合并双 workflow）

| 项 | 内容 |
|----|------|
| Spec | `docs/spec-registry-workflow-unify.md` **v1.1.0**（Clarified） |
| Plan | `docs/plan-registry-workflow-unify.md` **v1.0.1**（Locked） |
| Tasks | `docs/tasks-registry-workflow-unify.md` **v1.0.2**（T01–T10 Implement 完成） |
| 验证日期 | 2026-12-14 |
| 验证人 | AI Implement + 自动化执行（本报告含人工审查结论栏） |
| 范围声明 | **仅验收本 Spec**。不覆盖远程 Registry 市场、实现档案 env、FastAPI 唯一入口。人审中断 / Jail / Egress / Intent / CTX / 限流 **不削弱**。 |

---

## 1. 结论摘要

| 判定 | 说明 |
|------|------|
| **规格符合性** | **有条件通过（Conditional Pass）** |
| 自动化核心门禁 | 全量 pytest **275 passed** · Registry/单图相关 **40 passed** · 双入口薄适配 + `qa_graph` 源码门禁 ✅ |
| Spec 级 Fail | **无** |
| 条件通过项 | 实网 LLM/Milvus/智谱冒烟未跑（Plan D20：非合入硬门禁）；双入口实机联跑未跑（以同源 `get_qa_graph()` 单例 + 元数据断言替代，AC-U4） |
| 工具链缺口 | **ruff / mypy**：**SKIP**；**无前端工程** lint/Vitest/build/e2e = **N/A** |

**合入建议：** Conditional Pass 可合入。条件项属运维/冒烟，**不回** Clarify/Plan/Tasks。

---

## 2. 全量自动化与工具链结果

| 检查项 | 命令 / 范围 | 结果 | 备注 |
|--------|-------------|------|------|
| 后端 pytest（全量） | `python -m pytest -q` | **PASS** **275 passed** | 2026-12-14；1 warning（LangGraph） |
| 后端 pytest（本能力） | `test_registry_*` / `test_qa_graph_meta` / `test_workflow_thin_adapter` / `test_dual_entry_graph_unify` | **PASS** **40 passed** | |
| 后端 ruff | — | **SKIP** | |
| 后端 mypy | — | **SKIP** | |
| 前端 lint/Vitest/build/E2E | — | **N/A** | |

静态探针：

- `utils/capability_registry.py`：默认五 ID；`[registry]` 日志；拒重复；缺配置透传 `ConfigMissingError`
- `graph/qa_graph.py`：唯一 `StateGraph`；`interrupt_before=['human_approval']`；工具/LLM 经 Registry
- `workflow.py` / `workflow_gradio.py`：无 `StateGraph(`；`graph = get_qa_graph()`
- `docs/CONFIG.md` §1.1：五个默认逻辑 ID；无实现档案 env
- 既有双入口门禁已改锚定 `qa_graph`（Tasks v1.0.2）

---

## 3. Spec 验收表（逐条 AC）

图例：✅ 通过 · ⚠️ 条件通过 · ❌ 未通过 · — 不适用

### 3.1 Registry 解析

| 验收标准 | 实现证据 | 自动化测试 | 运行结果 | 人工审查 |
|----------|----------|------------|----------|----------|
| **AC-L1** 文本 LLM | `ensure_defaults`→`llm.text`；节点 `llm_registry.resolve` | `test_resolve_llm_text_fake`；intent/prepare/evaluate wire | ✅ | ✅ |
| **AC-L2** 多模态 LLM | `llm.multimodal`→`get_multimodal_llm` | `test_resolve_llm_multimodal_fake` | ✅ | ✅；⚠️ 实网非门禁 |
| **AC-L3** 未知 LLM ID | `RegistryLookupError` | `test_unknown_id_*` | ✅ | ✅ |
| **AC-T1** 上下文工具 | `tool.search_context` | `test_resolve_tools_are_graph_tools`；qa_graph 源码 | ✅ | ✅ |
| **AC-T2** 联网工具 | `tool.web_search`→`my_search`→`run_tool` | defaults + `test_web_search_tool_source_still_uses_run_tool` | ✅ | ✅；⚠️ 实网非门禁 |
| **AC-T3** 未知 Tool ID | `RegistryLookupError` | `test_registry_core` 未知路径 | ✅ | ✅ |
| **AC-R1** 默认检索器 | `retriever.kb_default`；`search_node` resolve | `test_registry_retriever_wire` | ✅ | ✅；⚠️ Milvus 实网非门禁 |
| **AC-R2** 未知 Retriever | `RegistryLookupError` | core 未知路径 | ✅ | ✅ |
| **AC-I1** 测试注入 | `reset` + `register` Fake | `test_inject_*`；defaults / wire | ✅ | ✅ |

### 3.2 合并双 workflow

| 验收标准 | 实现证据 | 自动化测试 | 运行结果 | 人工审查 |
|----------|----------|------------|----------|----------|
| **AC-U1** 单一权威图 | 仅 `qa_graph.py` 含 `StateGraph` | `test_workflow_thin_adapter`；`test_dual_entry_*` | ✅ | ✅ |
| **AC-U2** 路由类别一致 | 同单例 + 节点名集合 | `test_qa_graph_meta`；intent 门禁改锚 qa_graph | ✅ | ✅ |
| **AC-U3** 人审中断保留 | `interrupt_before` 含 `human_approval` | meta / coexist / 多条双入口门禁 | ✅ | ✅ |
| **AC-U4** 双入口行为类别 | `workflow.graph is workflow_gradio.graph` | `test_workflow_modules_share_same_graph_object` | ✅ | ✅；⚠️ 无实机联跑 |

### 3.3 配置与安全并存

| 验收标准 | 实现证据 | 自动化测试 | 运行结果 | 人工审查 |
|----------|----------|------------|----------|----------|
| **AC-C1** 默认 ID 文档化 | `docs/CONFIG.md` §1.1 | `test_registry_config_doc` | ✅ | ✅ |
| **AC-C2** 失败不泄密钥 | 未知/缺配置断言无 `sk-` | `test_registry_ac_combo`；core | ✅ | ✅ |
| **AC-P1** 不削弱 Jail/Egress/Filter | 未改 path_jail/egress；web→`my_search`/`run_tool` | coexist + egress 门禁 | ✅ | ✅ |
| **AC-P2** 不改 Intent 语义 | 仍用 `route_by_intent`；仅搬迁 | qa_graph 源码 + intent 门禁 | ✅ | ✅ |

### 3.4 边界 / 异常挂钩

| ID | 结论 |
|----|------|
| B-1…B-7 | ✅（多模态关/联网关语义保留；大小写归一；薄适配；观测无关） |
| E-1…E-5 | ✅（未知/缺配置/拒重复/人审不可删/Egress 不绕过） |

---

## 4. 通用检查项映射

| 检查主题 | 本 Spec 映射 | 结论 | 回退阶段 |
|----------|--------------|------|----------|
| 任务中断 / 恢复 | AC-U3：`interrupt_before` 保留 | ✅ | — |
| 双入口漂移 | AC-U1/U4：单权威图 + 单例 | ✅ | — |
| 可插拔装配 | Registry 按逻辑 ID | ✅ | — |
| 过程留痕 | `[registry] unknown_id\|duplicate_id\|resolve_failed` | ✅ | — |
| 计划可追溯 | Plan v1.0.0→1.0.1；Tasks v1.0.0→1.0.2 | ✅ | — |
| 安全控制 | 不泄密钥；不绕过 Jail/Egress；不改 Intent | ✅ | — |

**未通过项：** 无 Spec 级 Fail。条件项（实网冒烟、实机双入口）**不**触发回 Clarify/Plan/Tasks。

---

## 5. 人工审查摘要

| 主题 | 结论 |
|------|------|
| 注册解析 | 五默认 ID 懒登记；fill-missing 支持测试注入；重复注册拒绝 |
| 图权威 | 拓扑仅在 `qa_graph`；CLI/Gradio 仅 I/O + `get_qa_graph()` |
| 人审 | compile 仍含 `interrupt_before=['human_approval']` |
| 安全并存 | `my_search` 仍走 `run_tool`；Intent 路由表未改业务含义 |
| Implement 反馈 | 旧双入口源码门禁改锚 `qa_graph`（Tasks 缺口，已记 v1.0.2） |

---

## 6. 合并记录

| 项 | 内容 |
|----|------|
| 建议合入 | **是**（Conditional Pass） |
| 合入范围 | `utils/capability_registry.py`；`graph/qa_graph.py`；`workflow.py`/`workflow_gradio.py` 薄适配；`search_node`/`intent_node`/`prepare_context_node`/`evaluate_node`；`docs/CONFIG.md`；相关 tests（含双入口门禁适配） |
| 合入前必读 | 生产仍依赖既有 LLM/Milvus/Egress 配置；Registry 本迭代无档案 env |

---

## 7. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 Validate：Conditional Pass；275 pytest；逐条 AC 覆盖 |

---

**SDD 闭环：** Specify → Clarify → Plan → Tasks → Implement → **Validate（本报告）** 完成。
