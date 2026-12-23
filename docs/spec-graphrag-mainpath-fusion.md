# Spec：GraphRAG 与主路径融合

| 项 | 内容 |
|----|------|
| 规格 ID | SPEC-GRAPHRAG-MAINPATH-FUSION-001 |
| 文件说明 | 本能力的 SDD Specify 产物；与配置外置、Jail/Filter、Langfuse、Checkpointer、Intent、CTX、限流、Egress、Registry、Worker、中间件、黄金集/改写重排 Spec **并列，不覆盖** |
| 版本 | **1.1.0** |
| 状态 | **Clarified**（Q1–Q8 已关闭；可进入 Plan） |
| 日期 | 2026-12-14 |
| 对应能力 | 改进差距分析 P2：「GraphRAG 与主路径融合」；PRD 模块 F / M5 |
| 宪法引用 | `docs/constitution.md` §1、§2.3（图能力须经编排层统一入口，禁止无观测影子系统） |
| 前置依赖 | Intent 路由表已存在（Clarified 前 `multi_hop` 降级为 `kb_qa`）；向量检索主路径与人审/评估已验收 |
| SDD 步骤 | Specify + Clarify（只描述系统行为，不描述实现方式） |

**阅读说明：**  
- **GraphRAG 路径**：面向「关系 / 多跳」类问题，从图知识中取证并生成可解释答案（可附实体/关系摘要）。  
- **主路径融合**：与现有多模态向量 RAG **同一编排入口**分流，不得成为旁路影子系统。  
- **统一引用**：图侧与向量侧证据使用可区分且一致的引用语义。  

---

## 1. 背景与目标（做什么）

当前系统：课件 GraphRAG 能力未进主编排；`multi_hop` 被降级为 `kb_qa`；缺少统一引用。

**本规格目标：**

1. 总开关允许时，经统一编排入口按**意图分流**接入图问答；  
2. 图未就绪或故障时 **fail-open 到向量 `kb_qa`**；  
3. 统一引用字段可区分 `vector` / `graph`；  
4. 合入硬门禁为离线 Fake；  
5. 不削弱既有 Jail / 人审 0.7 / 限流 / Egress / Registry / Worker / 租户 / 黄金集门禁。

---

## 2. 角色与用户故事

| ID | 故事 | 优先级 |
|----|------|--------|
| US-1 | 关系/多跳问题可走图增强路径 | P0 |
| US-2 | 普通语义题仍走向量主路径 | P0 |
| US-3 | 图未就绪/故障自动回退向量 | P0 |
| US-4 | 引用可区分向量命中 / 图命中 | P0 |
| US-5 | 不放宽 Jail/租户/限流/人审 | P0 |

---

## 3. 功能范围（In Scope）

### 3.1 总开关与就绪态

- 外置总开关 `GRAPHRAG_ENABLED`；**默认 false**（Q1）。  
- **关闭**：与已验收主路径一致；`multi_hop` **降级为 `kb_qa`**，不空路由。  
- **开启且图未就绪**：降级向量路径 + 可区分信号（Q2）；不得静默假装已图检索。  
- 非法开关：回退 **false** + **`[graph-config]`**（Q6）。

### 3.2 分流策略（唯一：意图分流，Q3=A）

- **`multi_hop` + 开关开启 + 图就绪** → 图问答路径（一等公民意图，不再无条件降级）。  
- **`kb_qa`** → 向量检索主路径（不强制并行图召回）。  
- 同一意图 + 同一配置下路由稳定可测；CLI / Gradio 共用语义。

### 3.3 图问答行为

- 走图时：基于自然语言返回答案，并附带至少一种可检查的图侧证据摘要。  
- **本迭代不含**实体关系抽取写入 Neo4j（Q4=Out）；以可注入图问答端口 + Fake（可选实连）满足行为验收；真实入库另项。

### 3.4 统一引用（Q5）

- 证据条目最小字段：`source_type`（`vector`|`graph`）、`id_or_key`、`snippet`。  
- 引用组装失败不得抹掉已成功侧证据（在本策略下主要用于「图成功 / 向量成功」各自构建时的完整性；**并行双侧 AC-C2 不适用**，见 §6.3）。

### 3.5 故障与降级（Q2/Q6）

- 图查询异常 / 未就绪：fail-open 到向量 `kb_qa`；日志 **`[graph-degraded]`**。  
- 不得因图故障绕过人审或放宽评估阈值。

### 3.6 配置与文档

- 文档化总开关、默认关闭、降级行为、`[graph-config]` / `[graph-degraded]`。  
- CONFIG / `.env.example`；密钥禁止入库。

### 3.7 与既有能力并存

- 不改变 0.7 / 人审；不放宽 Jail / Filter / 限流 / Egress / Registry / Worker / 租户 / 黄金集。  
- 观测：经既有节点 wrap / 可测挂载即可，不新建成本看板（Q8）。

---

## 4. Out of Scope

- Microsoft GraphRAG 社区流水线生产化；图运维后台；Langfuse 成本看板；实网 Neo4j 作 CI 硬门禁；Neo4j 抽取入库（另项）；并行召回融合（Q3≠B）。

---

## 5. 业务规则

| ID | 规则 |
|----|------|
| BR-1 | 图能力经统一编排入口接入。 |
| BR-2 | 开关关闭 ⇒ 不改变已验收向量主路径；`multi_hop`→`kb_qa`。 |
| BR-3 | 图故障/未就绪 ⇒ 降级向量 + `[graph-degraded]`。 |
| BR-4 | 引用可区分 `vector` / `graph`，含 `id_or_key` 与 `snippet`。 |
| BR-5 | 不削弱既有已锁定 AC。 |
| BR-6 | 硬门禁不得依赖实网 Neo4j。 |

---

## 6. 验收标准（Given / When / Then）

### 6.1 开关与分流

#### AC-S1　关闭时与现状一致

- **Given** `GRAPHRAG_ENABLED=false`；  
- **When** 意图为 `multi_hop`（置信度足够）；  
- **Then** 路由到向量 `kb_qa` 路径（与开启图节点相对）；**And** 不空路由；**And** 不进入图问答成功路径。

#### AC-S2　开启且就绪时 `multi_hop` 走图

- **Given** 开关 true 且图端口就绪（Fake 可）；  
- **When** 意图 `multi_hop`（置信度足够）；  
- **Then** 进入图问答路径；**And** 返回含 `source_type=graph` 的引用或图侧证据摘要。

#### AC-S3　`kb_qa` 仍走向量

- **Given** 开关 true；意图 `kb_qa`；  
- **When** 路由；  
- **Then** 走向量主路径；**And** 不以「仅图、无向量」作为该意图的唯一成功路径。

### 6.2 降级

#### AC-D1　未就绪或故障降级

- **Given** 开关 true；图未就绪或图调用故障；  
- **When** `multi_hop` 进入编排；  
- **Then** 降级到向量 `kb_qa` 路径（夹具下可完成）；**And** 出现 `[graph-degraded]`；**And** 不因图故障整体失败合法问答。

### 6.3 统一引用

#### AC-C1　引用来源类型可区分

- **Given** 夹具构造含 vector 与/或 graph 的证据；  
- **When** 构建引用列表；  
- **Then** 每条含 `source_type`、`id_or_key`、`snippet`；**And** 能区分 `vector` 与 `graph`。

#### AC-C2　一侧失败不抹掉另一侧

- **状态：N/A（本迭代）** — Q3=意图分流，无强制并行双侧召回；不作为合入验收项。并行融合若未来开启须另立 Spec/修订。

### 6.4 配置与硬门禁

#### AC-G1　配置可外置并文档化

- **Given** CONFIG 与 `.env.example`；  
- **When** 审查；  
- **Then** 可知 `GRAPHRAG_ENABLED` 默认 false、降级含义；非法配置回退 + `[graph-config]`。

#### AC-G2　离线硬门禁

- **Given** 无有效 Neo4j 凭证；  
- **When** 合入硬门禁；  
- **Then** Fake/夹具可判定 AC-S*/D*/C1/G1/P*；不因缺实网无法判定。

### 6.5 并存

#### AC-P1　不削弱 Jail / 限流 / 人审 / 租户

#### AC-P2　不削弱 Egress / Registry / Worker / 黄金集 / 评估 0.7

---

## 7. 澄清结论（已关闭）

| ID | 问题 | 锁定结论 |
|----|------|----------|
| Q1 | 总开关默认 | **false** |
| Q2 | 开启未就绪 | **降级向量 + `[graph-degraded]`** |
| Q3 | 融合策略 | **A. 意图分流（`multi_hop`→图）** |
| Q4 | Neo4j 抽取入库 | **Out**（问答端口 + Fake） |
| Q5 | 引用字段 | **`{source_type, id_or_key, snippet}`** |
| Q6 | 日志前缀 | **`[graph-degraded]`** / **`[graph-config]`** |
| Q7 | 硬门禁 | **仅 Fake/夹具** |
| Q8 | 观测 | **既有 wrap / 可测挂载；无成本看板** |

---

## 8. 明确不交付（本迭代）

Microsoft GraphRAG 全链路生产化；Neo4j 入库；并行召回融合；Langfuse 成本看板；实网硬门禁；放宽人审/0.7/Jail/租户。

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0-draft | 2026-12-14 | 首版 Draft |
| 1.1.0 | 2026-12-14 | Clarify：Q1–Q8 全 A；AC-C2 标 N/A；策略锁意图分流 |

---

**下一步（SDD）：** Plan（逐条覆盖 AC）→ Tasks → Implement → Validate。
