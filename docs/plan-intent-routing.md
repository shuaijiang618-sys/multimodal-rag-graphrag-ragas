# Plan：Intent 节点 + 意图路由表

| 项 | 内容 |
|----|------|
| 计划 ID | PLAN-INTENT-ROUTE-001 |
| 版本 | **1.1.0** |
| 状态 | **Locked**（设计决策已拍板，可拆 Tasks） |
| 日期 | 2026-12-14 |
| 对应 Spec | `docs/spec-intent-routing.md` **v1.1.0**（SPEC-INTENT-ROUTE-001，Clarified） |
| 宪法引用 | `docs/constitution.md` §3.1、§3.2、§3.4、§3.7 |
| 前置依赖 | SPEC-CFG-EXT-001；问答图 `workflow.py` / `workflow_gradio.py`；Langfuse `wrap_node`（D18：节点必挂；观测关则为 NoOp） |
| SDD 约束 | **不修改** Spec AC；不覆盖其它 Plan；**不改**评估阈值 `0.7`、人审 approve/rejected、Jail/Filter/Checkpointer |
| 修订说明 | v1.1.0：关闭 D6/D8/D17/D24 分叉；对齐 web 路径与评估链；通过标准四项核验 |

---

## 0. 已拍板决策清单（Locked Decisions）

| ID | 决策 | 来源 |
|----|------|------|
| D1 | Settings：`INTENT_CONFIDENCE_THRESHOLD` 默认 **0.65**；非法/越界 → 回退 **0.65** + `log.warning` 前缀 `[intent-config]` | Clarify Q1/Q8 / AC-S2 / E-3 |
| D2 | 状态字段（`MultiModalRAGState`）：`intent: str`、`intent_confidence: float`、`intent_slots: dict \| None`、`intent_routed: str`（实际路由意图，含低置信强制 clarify 后的值） | AC-I2 / AC-I3 |
| D3 | 新建 **`graph/intent_route_table.py`**：模块级常量 **`INTENT_ROUTE_TABLE`**（`dict[str, str]`：意图 → 图节点名）；文档 `docs/CONFIG.md` 引用同表语义；**禁止**只靠 Prompt 表达映射 | AC-R7 / BR-1 |
| D4 | 路由表静态终稿：`chitchat→chitchat_node`、`kb_qa→first_chatbot`、`image_search→retriever_node`、`clarify→clarify_node`、`refuse→refuse_node`、`web_fallback→web_fallback`（哨兵值，**仅**由 `route_by_intent` 按 D12 展开） | §3.2 / AC-R* |
| D5 | 规范化（路由前唯一）：`multi_hop`→`kb_qa`；`ops_ingest`→`refuse`；未知/非法→`clarify` 且 `confidence=0` | Q3/Q6/Q7 / AC-R8 / AC-P2 |
| D6 | 置信门（唯一）：规范化后若 `intent_confidence < threshold` → 设置 `intent_routed=clarify` 且 `route_by_intent` **返回** `clarify_node`；**不**改写原始 `intent` 字段 | AC-I3 / BR-3 |
| D7 | 比较运算符锁定：**`<` 澄清，`>=` 原意图** | Spec B-4 |
| D8 | 新建 **`graph/intent_node.py`**：`intent_node(state, config)`；协议 **`IntentClassifier`**；生产 **`LlmIntentClassifier`**：有图用 `get_multimodal_llm()`，否则 `get_llm()`，产出 JSON `intent/confidence/slots`；测试 **`FakeIntentClassifier`** 可注入 | AC-I1 / DoD |
| D9 | **仅图像短接（唯一）**：`input_type==only_image` 时 **不调用** LLM 分类器，直接 `intent=image_search`、`confidence=1.0` | Q4 / AC-R6 / B-2 |
| D10 | 分类失败/超时/缺字段：捕获后设 `intent=clarify`、`confidence=0`，日志 `[intent-degraded]`；**禁止**默认为 `kb_qa` | Q2 / AC-P1 / E-1/E-2 |
| D11 | 超时：`INTENT_TIMEOUT_MS` 默认 **5000**；非法回退 5000 | E-1 |
| D12 | `web_fallback`：若 `settings.enable_web_search` 为 true → 节点 **`fourth_chatbot`**（既有联网工具路径入口）；若 false → 节点 **`web_disabled_node`**，固定用户文案含 **「联网未启用」**，不调用检索/联网工具 | Q5 / AC-R5 |
| D13 | 新终端节点（无工具、不进知识库检索）：`chitchat_node`、`clarify_node`、`refuse_node`、`web_disabled_node`；实现放在 **`graph/intent_reply_nodes.py`** | AC-R1/R3/R4/R5 |
| D14 | 图拓扑（双入口一致）：`START→process_input→intent_node→route_by_intent`；**删除** `process_input` 上仅靠 `route_only_image` 直连 `retriever_node`/`first_chatbot` 的旧边（改为意图表）；`kb_qa`/`image_search` 之后接既有评估/人审子路径 | AC-I1 / AC-S1 / B-2 |
| D15 | `route_by_intent` 置于 **`graph/all_router.py`**；只读状态 + `INTENT_ROUTE_TABLE` + 阈值门 + D12 开关；单测可无 LLM | AC-R7 |
| D16 | **削弱** `first_chatbot` 中「必须调用 search_context」类强制路由话术：改为「若已进入知识问答路径，可使用检索工具」；**路由不再依赖该 Prompt** | BR-1 |
| D17 | 进入 `evaluate_node`/`human_approval` 的**仅** `kb_qa`→`first_chatbot…` 与 `image_search`→`retriever_node…` 既有链；`chitchat`/`clarify`/`refuse`/`web_disabled`→**END**；`web_fallback` 开启→`fourth_chatbot` 链（与现网 fourth 一致，**不**接 evaluate） | BR-7 |
| D18 | 观测：**必须**对 `intent_node` 与四个回复节点 `wrap_node`；span 属性至少 `intent`、`intent_confidence`（观测关=NoOp，无影响） | Langfuse 并存 |
| D19 | 双文件 `workflow.py` 与 `workflow_gradio.py` **同一套**节点名与边；禁止一端旧路由一端新意图 | AC-S1 |
| D20 | 多意图：分类器契约要求只返回**一个**主意图；若模型返回列表，取 **confidence 最大** 的一条再规范化（Q9） | Q9 / B-3 |
| D21 | Validate：Fake 分类器 + 路由表单测 **必过**；真实 LLM 意图冒烟 **非**合入硬门禁 | DoD |
| D22 | 文档：CONFIG + `.env.example` 写阈值/超时；附录打印路由表意图列表 | AC-S2 / AC-R7 |
| D23 | 不改：评估阈值、人审语义、Jail、Filter、Checkpointer、top_k | OoS |
| D24 | `refuse`（含 ops 降级）用户可见**全文固定模板**：`很抱歉，该请求无法处理或不予执行。`；**零** `retriever_node`/`search_context` 调用 | AC-R4 |
| D25 | `clarify_node` 用户可见模板必须以问句收尾（固定后缀 `？`）；允许 slots 填入缺失项说明 | AC-R3 |
| D26 | `web_disabled_node` 用户可见全文固定含子串 **`联网未启用`** | AC-R5 |

---

## 0.1 架构师速览（≤5 分钟）

| 项 | 一句话 |
|----|--------|
| 改什么 | `process_input` 后插入 `intent_node`，用表驱动分流，去掉「仅模态二分 + Prompt 强制检索」 |
| 路由真相源 | `INTENT_ROUTE_TABLE` + `route_by_intent`（含置信门与联网开关） |
| 短路径 | chitchat/clarify/refuse/web_disabled → END（不评估） |
| 长路径 | kb_qa / image_search → 既有检索·生成·评估·人审 |
| 配置 | `INTENT_CONFIDENCE_THRESHOLD=0.65`，`INTENT_TIMEOUT_MS=5000` |
| 测试门禁 | FakeIntentClassifier；实 LLM 非硬门禁 |

---

## 1. 目标与非目标

### 1.1 目标

主路径必经 `intent_node`；显式 `INTENT_ROUTE_TABLE` 分流；低置信/失败/未知 → 澄清；仅图像 → `image_search`；联网关 → 「联网未启用」；双入口一致。

### 1.2 非目标

与 Spec §8 一致：无 GraphRAG 开通、无建库执行、无独立安全分类器产品。

---

## 2. 技术选型（全部已锁定）

| 决策 | 选型（终稿） | 理由 |
|------|----------------|------|
| 分类器 | LLM 结构化 JSON + Fake 注入 | 可测、可演进 |
| 仅图像 | 短接 `image_search` | Q4 确定性 |
| 路由真相源 | `INTENT_ROUTE_TABLE` + `route_by_intent` | BR-1 |
| 配置 | Settings 阈值/超时 | cfg-ext |
| 短答/澄清/拒答 | 独立节点，无检索工具 | AC-R1/R3/R4 |
| 测试 | FakeIntentClassifier | D21 |

**明确不引入：** 规则引擎与 LLM 双主路径并行、独立安全分类器微服务、Redis 意图缓存（本迭代）。

---

## 3. 架构

### 3.1 逻辑结构

```
START
  → process_input          # 既有：input_type / input_text / input_image
  → intent_node            # D8/D9/D10：写 intent / confidence / slots
  → route_by_intent        # D5/D6/D12/D15
        ├─ chitchat_node ──────────────► END
        ├─ clarify_node ───────────────► END
        ├─ refuse_node ────────────────► END
        ├─ web_disabled_node ──────────► END
        ├─ first_chatbot ──► (既有 search_context / … / evaluate / human)   # kb_qa
        ├─ retriever_node ─► third_chatbot → evaluate → …                 # image_search
        └─ fourth_chatbot ─► web_search_node → …（enable_web_search；不进 evaluate）
```

### 3.2 IntentResult（逻辑字段）

| 字段 | 类型 | 说明 |
|------|------|------|
| intent | str | 规范化前原始或已规范 |
| confidence | float | 0..1 |
| slots | dict | 可空 |

### 3.3 路由表终稿

| intent（规范化后） | 目标节点 |
|--------------------|----------|
| chitchat | `chitchat_node` |
| kb_qa | `first_chatbot` |
| image_search | `retriever_node` |
| clarify | `clarify_node` |
| refuse | `refuse_node` |
| web_fallback | 哨兵 `web_fallback` → **仅** `route_by_intent` 内按 D12 展开为 `fourth_chatbot` 或 `web_disabled_node` |

说明：表内不写死两个物理节点；展开逻辑**只允许**出现在 `route_by_intent` 一处。

---

## 4. 配置

| 变量 | 默认 | 说明 |
|------|------|------|
| `INTENT_CONFIDENCE_THRESHOLD` | `0.65` | `<` → 澄清 |
| `INTENT_TIMEOUT_MS` | `5000` | 分类调用超时 |

---

## 5. 代码接触面

| 路径 | 变更 |
|------|------|
| `utils/settings.py` | 阈值/超时字段 |
| `graph/my_state.py` | intent 三字段 |
| `graph/intent_route_table.py` | 新建表 |
| `graph/intent_node.py` | 分类 + 短接 + 降级 |
| `graph/intent_reply_nodes.py` | chitchat/clarify/refuse/web_disabled |
| `graph/all_router.py` | `route_by_intent`；调整/移除旧 `route_only_image` 作为主分流 |
| `graph/workflow.py` / `workflow_gradio.py` | 挂节点与边；改 first_chatbot Prompt（D16） |
| `docs/CONFIG.md` / `.env.example` | 文档 |
| `tests/test_intent_*.py` | 全 AC Fake 测 |

---

## 6. 逐条验收标准覆盖

### 6.1 Intent 判定

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-I1** | 边：`process_input→intent_node→…`；无旁路 | **单测**图结构 / 调用 Fake 后状态有 intent |
| **AC-I2** | 状态写入 `intent`/`intent_confidence` | **单测** chitchat vs kb_qa 不同 |
| **AC-I3** | Fake 返回 conf=0.5、threshold=0.65 → `route_by_intent`==`clarify_node`；断言未进 retriever/first | **单测** |

### 6.2 路由表

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-R1** | chitchat→`chitchat_node`；节点无 search/retriever 调用 | **单测** mock |
| **AC-R2** | kb_qa→`first_chatbot` | **单测** route 目标 |
| **AC-R3** | clarify→`clarify_node`；输出含问号或澄清模板 | **单测** |
| **AC-R4** | refuse→`refuse_node`；无检索调用 | **单测** |
| **AC-R5** | enable_web_search false→`web_disabled_node` 文案「联网未启用」；true→`fourth_chatbot` | **单测** |
| **AC-R6** | only_image 短接 image_search→`retriever_node` | **单测** |
| **AC-R7** | `INTENT_ROUTE_TABLE` 可 import；CONFIG 列出意图 | **单测**+文档审查 |
| **AC-R8** | normalize `multi_hop`→kb_qa→`first_chatbot` | **单测** |

### 6.3 一致性与配置

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-S1** | 双 workflow 同源节点/边；源码断言 | **源码单测** |
| **AC-S2** | Settings 读 env；改阈值后低置信澄清 | **单测** |

### 6.4 失败

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-P1** | Fake 抛错 → clarify + `[intent-degraded]` | **单测** caplog |
| **AC-P2** | intent=`unknown_xyz` → clarify | **单测** |

### 6.5 边界 / 异常挂钩

| Spec | 挂钩 |
|------|------|
| B-1 | 既有入口 / clarify |
| B-2 | D9 |
| B-3 | D20 |
| B-4 | D7 |
| B-5 | D12 |
| B-6 | D5 |
| B-7 | 观测旁路 |
| B-8 | 每轮重新 `intent_node` |
| B-9 | ops→refuse |
| E-1–E-5 | D10/D1/D3/D24 |

---

## 7. 时序

```
请求
  → process_input
  → intent_node
       only_image? → image_search@1.0
       else → classifier（超时/失败 → clarify@0 + [intent-degraded]）
       normalize(multi_hop/ops/unknown)
  → route_by_intent
       conf < threshold? → clarify_node
       web_fallback? → 看 enable_web_search
       else → INTENT_ROUTE_TABLE[intent]
  → 终端短路径 END 或既有 RAG/评估链
```

---

## 8. 测试与 DoD

| 层级 | 要求 |
|------|------|
| 单元 | I1–I3、R1–R8、S2、P1–P2、normalize、阈值回退 |
| 源码 | S1 双入口 |
| 文档 | R7/S2 |
| 回归 | 全量 pytest；jail/filter/langfuse/checkpointer 仍绿 |
| 实 LLM | 非硬门禁（D21） |

---

## 9. 实施分期（供 Tasks）

| 阶段 | 内容 | 退出 |
|------|------|------|
| P1 | Settings + state + route_table + normalize/route 纯函数测 | S2/R7/R8/P2 |
| P2 | intent_node + Fake/LLM + reply 节点 | I1–I3/P1/R3/R4 |
| P3 | 双 workflow 接线 + 改 first_chatbot Prompt + wrap | R1/R2/R5/R6/S1 |
| P4 | CONFIG + 全 AC 回归 | DoD |

Tasks ≤3 文件/任务。

---

## 10. 风险与缓解（已选，无并行分叉）

| 风险 | 缓解 |
|------|------|
| LLM 意图不稳 | Fake 门禁；生产可后续加规则辅助（另迭代） |
| 双 workflow 漂移 | D19 同源 |
| Prompt 回潮强制检索 | D16 改话术 + 路由表单测 |
| 短答被评估误伤 | D17 短路径跳过 evaluate |
| web 双目标混淆 | D12 仅在 `route_by_intent` 一处展开 |

---

## 11. Spec 验收追溯总表

| Spec ID | Plan 节 | 设计摘要 | 验证 |
|---------|---------|----------|------|
| AC-I1 | §6.1 | process→intent 必经 | 单测 |
| AC-I2 | §6.1 | 状态字段 | 单测 |
| AC-I3 | §6.1 | conf 门 → clarify | 单测 |
| AC-R1 | §6.2 | chitchat 节点 | 单测 |
| AC-R2 | §6.2 | → first_chatbot | 单测 |
| AC-R3 | §6.2 | clarify 节点 | 单测 |
| AC-R4 | §6.2 | refuse 节点 | 单测 |
| AC-R5 | §6.2 | D12 开关 | 单测 |
| AC-R6 | §6.2 | only_image 短接 | 单测 |
| AC-R7 | §6.2 | INTENT_ROUTE_TABLE | 单测+文档 |
| AC-R8 | §6.2 | multi_hop→kb_qa | 单测 |
| AC-S1 | §6.3 | 双入口 | 源码单测 |
| AC-S2 | §6.3 | 阈值外置 | 单测 |
| AC-P1 | §6.4 | 失败→clarify | 单测 |
| AC-P2 | §6.4 | 未知→clarify | 单测 |
| B/E | §6.5 | 全挂钩 | 单测/审查 |

**覆盖计数：主 AC 15/15**（I1–I3、R1–R8、S1–S2、P1–P2）。

---

## 12. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 Locked；逐条覆盖 AC |
| 1.1.0 | 2026-12-14 | 关 D6/D8/D17/D24 分叉；D17 与 fourth 评估链对齐；增 §0.1 速览 |

---

## 13. 通过标准核验（v1.1.0）

| # | 检查项 | 结果 | 说明 |
|---|--------|------|------|
| 1 | Spec 每条 AC 在 Plan 有对应设计 | **通过** | 15/15 见 §6 + §11 |
| 2 | 无「待定」或并行可选方案 | **通过** | 置信门只写 `intent_routed`；LLM 选型按是否有图；web 哨兵一处展开；refuse/clarify/web_disabled 文案锁定 |
| 3 | 任意两决策无矛盾 | **通过** | D2↔D6 字段一致；D17 明确 web 不进 evaluate（与 fourth 既有链一致）；短路径跳过评估 ≠ 改 0.7 阈值 |
| 4 | 30 分钟内可被架构师审完 | **通过** | §0 决策表 + §0.1 速览 + §3 拓扑；正文无未决分支 |

---

**下一步（SDD）：** 按 `docs/tasks-intent-routing.md`（T01–T12）检查后 Implement → Validate。
