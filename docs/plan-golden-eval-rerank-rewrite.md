# Plan：黄金集回归 CI；检索重排与改写

| 项 | 内容 |
|----|------|
| 计划 ID | PLAN-GOLDEN-EVAL-RERANK-REWRITE-001 |
| 版本 | **1.0.1** |
| 状态 | **Locked**（设计决策已拍板，可拆 Tasks） |
| 日期 | 2026-12-14 |
| 对应 Spec | `docs/spec-golden-eval-rerank-rewrite.md` **v1.1.0**（SPEC-GOLDEN-EVAL-RERANK-REWRITE-001，Clarified） |
| 宪法引用 | `docs/constitution.md` §1、§5、§6 |
| 前置依赖 | `retriever_node` / `retriever.kb_default`；Settings；中间件租户；既有 pytest 合入习惯 |
| SDD 约束 | **不修改** Spec AC；不覆盖其它 Plan；**不改**评估 0.7、人审、Jail、限流、Egress、Registry、Worker、中间件租户强制语义 |
| 修订说明 | v1.0.1：三项验证锁死 D14/D18/D19；v1.0.0 Locked |

> **For agentic workers:** Implement via Tasks；每任务 ≤3 文件。本 Plan 已锁定决策，Tasks 不得重新打开并行可选方案。

**Goal:** 离线黄金集可作合入硬门禁；检索路径可开关改写与重排，故障 fail-open。

**Architecture:** JSON 黄金集 + Fake 检索回归；`query_rewrite` → 初检 → `rerank` 挂在 `retriever_node`（及可单测的纯函数管线）。

**Tech Stack:** 现有 Python/pytest；默认改写为规范化（零新依赖）；默认重排为按 `score` 降序稳定排序（无强制 Cross-Encoder 服务）。

## Global Constraints

- 不得削弱 Jail / 限流 / 人审 / 租户 / Egress / Registry / Worker / 评估阈值。
- 硬门禁不得依赖实网 LLM/Milvus。
- 错误与日志不回显密钥。

---

## 0. 已拍板决策清单（Locked Decisions）

| ID | 决策 | 来源 |
|----|------|------|
| D1 | Settings：`RETR_REWRITE_ENABLED` 默认 **true**；布尔解析同中间件 D1 风格（真假字面量表；非法 → true + `[retr-config]`） | Q4 / AC-C1 / AC-R* |
| D2 | Settings：`RETR_RERANK_ENABLED` 默认 **true**；布尔解析同 D1（非法 → true + `[retr-config]`） | Q6 / AC-K* / AC-C1 |
| D3 | Settings：`RETR_TOP_K` 默认 **5**；非法/非正 → 5 + `[retr-config]` | Q3 / AC-G2 / AC-C1 |
| D4 | Settings：`GOLDEN_SET_PATH` 默认相对包根 **`eval/golden_set.json`**；空串回退该默认 + `[retr-config]` | AC-G1 / AC-C1 |
| D5 | 黄金集文件格式（唯一）：JSON 数组；每条对象字段 **必须**含 `id`（字符串样例 ID）、`query`（字符串）、`expected_ids`（非空字符串数组）；可选 `top_k`（缺省用 `RETR_TOP_K`） | AC-G1 |
| D6 | 仓库内置黄金集：**恰好 5 条**（满足 ≥5）；`expected_ids` 使用稳定虚构文档 ID（如 `doc_flink_01`），不依赖实网库内容 | Q1 / AC-G1 / AC-G4 |
| D7 | 新建 **`utils/golden_eval.py`**：`load_golden_set(path) -> list[dict]`；`run_golden_eval(retriever, *, path=None) -> EvalReport`；命中规则（唯一）：对每条样例，取检索返回的 **前 K 条** 的 `doc_id`，若 `expected_ids` 中**至少一个**出现在该集合中则该样例 pass | AC-G2 |
| D8 | `EvalReport` 字段（唯一）：`passed: bool`、`total: int`、`failures: list[{case_id, reason}]`；`reason` ∈ `miss_expected` / `empty_hits` / `bad_case`；**禁止**把密钥写入 report | AC-G3 |
| D9 | 合入硬门禁（唯一）：`tests/test_golden_eval_offline.py` 使用 **FakeRetriever**（内存 dict：query→hits），**不** import 实网 Milvus/LLM 客户端；`pytest` 该文件即硬门禁 | Q2 / AC-G4 |
| D10 | AC-G3 验证：同一 Fake 故意缺少某 `expected_id` 时 `run_golden_eval` 返回 `passed=False` 且 `failures[0].case_id` 等于该样例 `id` | AC-G3 |
| D11 | 新建 **`utils/query_rewrite.py`**：`rewrite_query(text: str) -> str`；默认实现 = `strip` + 连续空白压单空格（**不**调用 LLM）；`set_rewriter_for_tests(fn|None)` / `reset_for_tests()` 注入 Fake | AC-R1 / AC-R3 |
| D12 | 改写启用且结果为空或仅空白 → 视为无效，**使用原查询**（不抛） | Spec §3.2 |
| D13 | 改写异常：日志 `[retr-rewrite] result=degraded`；**返回原查询**；不抛穿 | Q5 / AC-R2 |
| D14 | 新建 **`utils/retriever_rerank.py`**：`Hit` 为 **`@dataclass`**（唯一）：`doc_id: str`、`text: str`、`score: float = 0.0`；`rerank(query: str, hits: list[Hit]) -> list[Hit]`；默认实现 = 按 `score` **降序**稳定排序（同分保相对序）；`set_reranker_for_tests(fn|None)` | AC-K1 / AC-K3 |
| D15 | 重排异常：日志 `[retr-rerank] result=degraded`；**返回输入 hits 原列表浅拷贝**；不抛穿；不得返回空列表替代非空初检 | Q7 / AC-K2 |
| D16 | 空 hits：改写仍可运行；重排 **no-op** 返回 `[]` | Spec §3.3 |
| D17 | 检索管线纯函数（唯一）`utils/retr_pipeline.py`：`retrieve_with_rewrite_rerank(query, search_fn, *, rewrite_enabled, rerank_enabled, top_k) -> list[Hit]`，顺序：① 若 rewrite_enabled 则 `q2=rewrite_query(q)` 否则 `q2=q` → ② `hits=search_fn(q2)` → ③ 若 rerank_enabled 则 `hits=rerank(q2, hits)` → ④ `return hits[:top_k]` | AC-R* / AC-K* |
| D18 | **强制挂载点**：`graph/search_node.py` 的 `retriever_node`：embedding 之后经 `retrieve_with_rewrite_rerank`。`search_fn` 分支（唯一）：`input_type=="only_image"` → `_get_retriever().dense_search(embedding, limit=RETR_TOP_K)`；**否则** → `_get_retriever().hybrid_search(embedding, rewritten_or_original_text, limit=RETR_TOP_K)`（替换原写死 `limit=3`）。返回映射为 `Hit`；无 score → `0.0` 且保初检序 | AC-R1 / AC-K1 |
| D19 | Hit 映射字段优先级（唯一）：`doc_id` 依次试 `doc_id` → `id` → `pk` → `filename`；`text` 依次试 `text` → `content` → `page_content`；皆无则 **跳过该条**（不中断整次） | AC-G2 |
| D20 | 重排不得新增 hits：默认与 Fake 重排器都只能重排/截断输入列表，**禁止**注入输入中不存在的 `doc_id`（单测断言集合 ⊆ 初检集合） | BR-3 |
| D21 | CONFIG.md + `.env.example` 文档化 `RETR_REWRITE_ENABLED` / `RETR_RERANK_ENABLED` / `RETR_TOP_K` / `GOLDEN_SET_PATH` | AC-C1 |
| D22 | 不改：评估 0.7、`interrupt_before`、Egress、Registry 默认 ID、INGEST_*、`MW_TENANT_REQUIRED` 默认语义 | AC-P1 / AC-P2 |
| D23 | 日志前缀：`[retr-config]`（配置）；`[retr-rewrite]`；`[retr-rerank]`；`[golden-eval]`（回归失败摘要，可含 case_id，禁密钥） | Spec |
| D24 | `search_context` 工具路径**本迭代不强制**改写/重排（避免双路径漂移扩大范围）；权威挂载为 **`retriever_node`**（D18）；黄金集回归测管线函数即可 | 范围锁定 |
| D25 | 布尔/整数 Settings 校验失败一律回退默认并打 `[retr-config]`，与 D1–D3 一致 | Q7 / AC-C1 |

---

## 0.1 架构师速览（≤5 分钟）

| 项 | 一句话 |
|----|--------|
| 黄金集 | `eval/golden_set.json`（5 条）+ Fake 回归 pytest |
| 改写 | 默认规范化；可注入；故障回原查询 |
| 重排 | 默认按 score 降序；故障保序 |
| 挂载 | `retriever_node` ← `retrieve_with_rewrite_rerank` |
| 硬门禁 | 无实网依赖 |

---

## 1. 目标与非目标

### 1.1 目标

离线黄金集硬门禁；改写/重排可关可测；故障 fail-open；配置外置。

### 1.2 非目标

强制商业 Cross-Encoder、A/B 平台、GraphRAG、实网硬门禁、改造 `search_context` 全路径。

---

## 2. 技术选型（全部已锁定）

| 决策 | 选型（终稿） | 理由 |
|------|----------------|------|
| 黄金集 | JSON 文件 | 可审查、可 diff |
| 回归 | pytest + FakeRetriever | Q2；零实网 |
| 默认改写 | 文本规范化 | 无新依赖；可注入测 AC-R1 |
| 默认重排 | score 降序稳定排序 | 无强制外部模型 |
| 挂载 | retriever_node + 管线函数 | 单一权威 |

**明确不引入：** 必选托管重排 API、Redis、新编排运行时。

---

## 3. 架构

```
retriever_node(state)
  → q = state.input_text
  → retrieve_with_rewrite_rerank(q, search_fn, flags, top_k)
       → rewrite? → search_fn(q2) → Hit[] → rerank? → [:K]
  → 写入 state 检索结果（既有字段语义不变）

pytest golden:
  FakeRetriever(query→hits) + load_golden_set → run_golden_eval → assert passed
```

### 3.1 模块

| 路径 | 职责 |
|------|------|
| `utils/settings.py` | RETR_* / GOLDEN_SET_PATH |
| `eval/golden_set.json` | 5 条黄金样例 |
| `utils/golden_eval.py` | 加载与回归 |
| `utils/query_rewrite.py` | 改写 |
| `utils/retriever_rerank.py` | Hit + 重排 |
| `utils/retr_pipeline.py` | 管线 |
| `graph/search_node.py` | 挂载 |
| `docs/CONFIG.md` / `.env.example` | 文档 |
| `tests/test_golden_*.py` / `test_retr_*.py` | AC |

---

## 4. 配置

| 变量 | 默认 | 含义 |
|------|------|------|
| `RETR_REWRITE_ENABLED` | `true` | 查询改写 |
| `RETR_RERANK_ENABLED` | `true` | 结果重排 |
| `RETR_TOP_K` | `5` | 截断 K |
| `GOLDEN_SET_PATH` | `eval/golden_set.json` | 黄金集路径 |

非法 → 回退上表 + `[retr-config]`。

---

## 5. 逐条验收标准覆盖

### 5.1 黄金集

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-G1** | D5–D6 文件 ≥5 条含 query/expected_ids | **文档/文件断言单测** |
| **AC-G2** | D7–D9 Fake + `run_golden_eval` | **`test_golden_eval_offline`** |
| **AC-G3** | D8/D10 failures 含 case_id | **单测** |
| **AC-G4** | D9 无实网 import | **源码门禁**（测试文件禁 `pymilvus`/`openai` 实连） |

### 5.2 改写

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-R1** | D11/D17 注入 Fake 改写为 Q'；search_fn 收到 Q' | **单测** |
| **AC-R2** | D13 抛错回原查询 + 日志 | **单测** + caplog |
| **AC-R3** | `RETR_REWRITE_ENABLED=false` 跳过改写 | **单测** |

### 5.3 重排

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-K1** | D14 Fake 将 B 置顶 | **单测** |
| **AC-K2** | D15 异常保序 | **单测** |
| **AC-K3** | 开关 false 保初检序 | **单测** |

### 5.4 配置与并存

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-C1** | D4/D21/D25 | **文档门禁测** |
| **AC-P1** | D22；源码门禁 jail/admit/interrupt/tenant | **并存门禁** |
| **AC-P2** | D22；egress/registry/ingest/0.7 | **并存门禁** |

---

## 6. 实施阶段（供 Tasks 拆分）

| 阶段 | 内容 | 对应 AC |
|------|------|---------|
| P1 | Settings RETR_*/GOLDEN_* | C1 |
| P2 | golden_set.json + golden_eval + 离线测 | G1–G4 |
| P3 | query_rewrite | R1–R3 |
| P4 | retriever_rerank | K1–K3 |
| P5 | retr_pipeline + search_node 挂载 | R/K 集成 |
| P6 | CONFIG + 并存 + 全量回归 | C1、P1–P2、DoD |

---

## 7. 风险与回滚

| 风险 | 缓解 |
|------|------|
| 默认规范化改写收益有限 | 可注入/后续换 LLM 改写，接口已锁 |
| score 全 0 时重排无变化 | 可接受；Fake 测 AC-K1；生产有分数则生效 |
| 仅挂 retriever_node | D24 明确；search_context 另项 |

回滚：`RETR_REWRITE_ENABLED=false` / `RETR_RERANK_ENABLED=false`。

---

## 8. 完成定义（DoD）

- [ ] §5 每条 AC 有证据  
- [ ] 黄金集离线 pytest 绿（无实网）  
- [ ] 改写/重排单测绿  
- [ ] retriever_node 源码含管线挂载  
- [ ] CONFIG / `.env.example` 含 RETR_*  
- [ ] 并存门禁 + 全量 pytest 绿  

---

## 9. Plan 通过标准（自检）

| # | 标准 | 结果 |
|---|------|------|
| 1 | Spec 每条 AC 均有对应设计 | **通过**（§5 全表 13 条） |
| 2 | 无「待定」或并行可选方案 | **通过**（v1.0.1 已锁死 D14/D18/D19） |
| 3 | 任意两决策无矛盾 | **通过**（检索分支唯一；Hit 字段序唯一；硬门禁仅 Fake；挂载唯一） |
| 4 | 不改 Spec AC 原文 | **通过** |
| 5 | 与既有能力并存 | **通过**（D22/D24） |

---

## 10. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 Locked；逐条覆盖 Spec v1.1.0 共 13 条 AC |
| 1.0.1 | 2026-12-14 | 三项验证：Hit 仅 dataclass；检索 dense/hybrid 分支与 limit=RETR_TOP_K；映射字段优先级锁死 |

---

**SDD 状态：** Implement / Validate **Pass** — 见 `docs/VALIDATE-golden-eval-rerank-rewrite.md`。
