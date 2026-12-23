# Tasks：黄金集回归 CI；检索重排与改写

| 项 | 内容 |
|----|------|
| 任务清单 ID | TASKS-GOLDEN-EVAL-RERANK-REWRITE-001 |
| 版本 | **1.0.0** |
| 对应 Plan | `docs/plan-golden-eval-rerank-rewrite.md` **v1.0.1（Locked）** |
| 对应 Spec | `docs/spec-golden-eval-rerank-rewrite.md` **v1.1.0（Clarified）** |
| 约定 | 每任务 **≤3 个文件**；仅实现 Plan 已写方案；禁止改评估 0.7/人审/Jail/限流阈值/Egress/Registry/Worker/中间件租户强制；不覆盖其它 `docs/tasks*.md`；不强制商业 Cross-Encoder；**不**改 `search_context` 全路径（Plan D24） |
| 路径前缀 | 代码相对 `代码/Multimodal_RAG/`；文档相对仓库 `docs/`；`.env.example` 在包根 |

**执行顺序：** 按 Task ID 数字序；有依赖须先完成依赖。

**阶段对照：** T01→P1；T02→P2；T03→P3；T04→P4；T05–T06→P5；T07–T08→P6。

---

## Task T01 — Settings RETR_* / GOLDEN_* 配置

**任务名称：** 扩展 Settings 支持改写/重排开关、Top-K、黄金集路径  

**计划依据：** Plan D1–D4、D25、§4；Spec AC-C1  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/settings.py`
2. `代码/Multimodal_RAG/tests/test_settings_retr.py`（新建）

**实施内容：**
- 新增：`RETR_REWRITE_ENABLED=true`、`RETR_RERANK_ENABLED=true`、`RETR_TOP_K=5`、`GOLDEN_SET_PATH=eval/golden_set.json`。
- 布尔解析：缺省/空→true；`1/true/yes/on`→true；`0/false/no/off`→false；其它→true + `[retr-config]`。
- `RETR_TOP_K`：非法/非正 → 5 + `[retr-config]`。
- `GOLDEN_SET_PATH`：空串 → 默认路径 + `[retr-config]`。
- 单测：默认、覆盖、非法回退。

**完成标准：**
- `get_settings()` 可读上述字段；单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_retr.py -q
```

**禁止扩展范围：**
- 禁止实现 rewrite/rerank/golden_eval。
- 禁止改 MW_/INGEST_/RATE_* 语义。

---

## Task T02 — 黄金集文件与离线回归

**任务名称：** 交付 5 条黄金集 + Fake 离线回归硬门禁  

**计划依据：** Plan D5–D10、D23；Spec AC-G1、AC-G2、AC-G3、AC-G4  

**依赖任务：** T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/eval/golden_set.json`（新建）
2. `代码/Multimodal_RAG/utils/golden_eval.py`（新建）
3. `代码/Multimodal_RAG/tests/test_golden_eval_offline.py`（新建）

**实施内容：**
- JSON 数组恰好 5 条；每条含 `id`/`query`/`expected_ids`（非空）。
- `load_golden_set` / `run_golden_eval` / `EvalReport`（D7–D8）；命中=expected 至少一个 ∈ Top-K `doc_id`。
- FakeRetriever：内存 query→hits；测试文件**禁止**实连 pymilvus/openai。
- 单测：全通过；故意 miss 时 `failures[0].case_id` 正确；无 `sk-`。

**完成标准：**
- 离线硬门禁测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_golden_eval_offline.py -q
```

**禁止扩展范围：**
- 禁止要求实网 Milvus/LLM。
- 禁止本任务改 `search_node`。

---

## Task T03 — query_rewrite 查询改写

**任务名称：** 实现可注入的查询改写（默认规范化，故障回原查询）  

**计划依据：** Plan D11–D13；Spec AC-R1、AC-R2、AC-R3  

**依赖任务：** T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/query_rewrite.py`（新建）
2. `代码/Multimodal_RAG/tests/test_query_rewrite.py`（新建）

**实施内容：**
- `rewrite_query`：默认 strip + 空白压缩；空结果视为无效由调用方用原查询（本函数返回原查询）。
- `set_rewriter_for_tests` / `reset_for_tests`。
- 异常：`[retr-rewrite] result=degraded` + 返回原查询。
- 单测：规范化；注入 Fake 改写；注入抛错回退；caplog。

**完成标准：**
- 改写单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_query_rewrite.py -q
```

**禁止扩展范围：**
- 禁止默认调用 LLM。
- 禁止本任务实现管线挂载。

---

## Task T04 — retriever_rerank 结果重排

**任务名称：** 实现 Hit dataclass 与可注入重排（默认按 score，故障保序）  

**计划依据：** Plan D14–D16、D20；Spec AC-K1、AC-K2、AC-K3  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/retriever_rerank.py`（新建）
2. `代码/Multimodal_RAG/tests/test_retriever_rerank.py`（新建）

**实施内容：**
- `@dataclass Hit(doc_id, text, score=0.0)`。
- 默认 `rerank`：score 降序稳定排序；空列表 no-op。
- 异常：`[retr-rerank] result=degraded` + 返回浅拷贝原列表。
- `set_reranker_for_tests`；单测 Fake 置顶 B；故障保序；输出 doc_id 集合 ⊆ 输入。

**完成标准：**
- 重排单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_retriever_rerank.py -q
```

**禁止扩展范围：**
- 禁止引入托管 Cross-Encoder 为默认。
- 禁止本任务改 `search_node`。

---

## Task T05 — retr_pipeline 管线函数

**任务名称：** 实现 rewrite→search→rerank→截断 Top-K 纯函数管线  

**计划依据：** Plan D17；Spec AC-R1、AC-R3、AC-K1、AC-K3  

**依赖任务：** T03、T04  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/retr_pipeline.py`（新建）
2. `代码/Multimodal_RAG/tests/test_retr_pipeline.py`（新建）

**实施内容：**
- `retrieve_with_rewrite_rerank(query, search_fn, *, rewrite_enabled, rerank_enabled, top_k)` 严格 D17 顺序。
- 单测：改写开启时 search_fn 收到 Q'；关闭时收到原 Q；重排开启改变序；关闭保序；截断长度为 K。

**完成标准：**
- 管线单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_retr_pipeline.py -q
```

**禁止扩展范围：**
- 禁止本任务改 `search_node`（留给 T06）。
- 禁止改黄金集格式。

---

## Task T06 — retriever_node 挂载管线

**任务名称：** 将 retriever_node 检索改为经管线；Hit 映射与 limit=RETR_TOP_K  

**计划依据：** Plan D18、D19、D24；Spec AC-R1、AC-K1  

**依赖任务：** T05、T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/search_node.py`
2. `代码/Multimodal_RAG/tests/test_retr_node_wire.py`（新建）

**实施内容：**
- `retriever_node`：embedding 后走 `retrieve_with_rewrite_rerank`；开关/K 读 Settings。
- `search_fn`：`only_image`→dense；否则 hybrid；`limit=RETR_TOP_K`。
- 映射 Hit 按 D19 字段优先级；写回既有 docs/images 状态语义（用 Hit 重建与原先兼容的结构）。
- 源码门禁：含 `retrieve_with_rewrite_rerank`、`RETR_TOP_K` 或 `retr_top_k`。

**完成标准：**
- 挂载门禁测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_retr_node_wire.py -q
```

**禁止扩展范围：**
- 禁止改造 `graph/tools.py` 的 `search_context`（D24）。
- 禁止削弱 resilient_call / Registry resolve。

---

## Task T07 — CONFIG 文档化 RETR_*

**任务名称：** 在 CONFIG 与 .env.example 文档化检索改写/重排/黄金集配置  

**计划依据：** Plan D21；Spec AC-C1  

**依赖任务：** T01  

**允许修改的文件：**
1. `docs/CONFIG.md`
2. `代码/Multimodal_RAG/.env.example`
3. `代码/Multimodal_RAG/tests/test_retr_config_doc.py`（新建）

**实施内容：**
- 文档化四变量默认与含义、`[retr-config]`、硬门禁为离线 Fake。
- `.env.example` 注释占位。
- 文档 rg 单测。

**完成标准：**
- 文档门禁绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_retr_config_doc.py -q
```

**禁止扩展范围：**
- 禁止新增无关 env。
- 禁止改其它配置语义。

---

## Task T08 — 并存门禁与全量回归

**任务名称：** AC-P1/P2 门禁 + 全量 pytest  

**计划依据：** Plan D22、§8 DoD；Spec AC-P1、AC-P2  

**依赖任务：** T02、T06、T07  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_retr_coexist_gates.py`（新建）
2. `代码/Multimodal_RAG/tests/test_retr_ac_combo.py`（新建）

**实施内容：**
- 并存：`interrupt_before`+`human_approval`；`assert_readable_path`；admit；egress `run_tool`；`submit_job`；`MW_TENANT_REQUIRED` 或 tenant 文案；评估 0.7 或 `route_human` 阈值未删。
- combo：黄金集文件 ≥5；`retrieve_with_rewrite_rerank` 在 search_node 源码中。
- 全量 pytest；失败仅在本清单允许文件内修，否则停并上报。

**完成标准：**
- 门禁绿；全量 pytest 绿；DoD 可勾。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_retr_coexist_gates.py tests/test_retr_ac_combo.py -q && python -m pytest -q
```

**禁止扩展范围：**
- 禁止实网冒烟作硬门禁。
- 禁止削弱 Jail/限流/人审/Egress。
- 禁止无关重构。

---

## 任务总表

| Task | 名称摘要 | 依赖 | 主 AC |
|------|----------|------|-------|
| T01 | Settings RETR_* | — | C1 |
| T02 | 黄金集离线回归 | T01 | G1–G4 |
| T03 | query_rewrite | T01 | R1–R3 |
| T04 | retriever_rerank | — | K1–K3 |
| T05 | retr_pipeline | T03,T04 | R/K |
| T06 | search_node 挂载 | T01,T05 | R1/K1 |
| T07 | CONFIG | T01 | C1 |
| T08 | 并存 + 全量 | T02,T06,T07 | P1–P2、DoD |

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版；按 Plan v1.0.1 P1–P6 拆 T01–T08；每任务 ≤3 文件 |

---

**下一步（SDD）：** Implement / Validate **Pass** — `docs/VALIDATE-golden-eval-rerank-rewrite.md`。
