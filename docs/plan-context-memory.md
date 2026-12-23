# Plan：上下文滑动窗口 + 摘要；长期记忆 TTL/去重

| 项 | 内容 |
|----|------|
| 计划 ID | PLAN-CTX-MEMORY-001 |
| 版本 | **1.0.2** |
| 状态 | **Locked**（设计决策已拍板，可拆 Tasks） |
| 日期 | 2026-12-14 |
| 对应 Spec | `docs/spec-context-memory.md` **v1.1.0**（SPEC-CTX-MEMORY-001，Clarified） |
| 宪法引用 | `docs/constitution.md` §3.1、§3.2、§3.5、§3.7 |
| 前置依赖 | SPEC-CFG-EXT；Filter `build_user_eq_filter`；Checkpointer；Intent 短路径；既有 `t_context_collection` 与 `search_context` / `save_context` |
| SDD 约束 | **不修改** Spec AC；不覆盖其它 Plan；**不改**评估路由阈值语义、人审、Jail、Filter 安全构造、Checkpointer、Intent 路由表 |
| 修订说明 | v1.0.2：D9 显式列入 `skip_long_term_memory`（与 D19/Tasks 对齐） |

---

## 0. 已拍板决策清单（Locked Decisions）

| ID | 决策 | 来源 |
|----|------|------|
| D1 | Settings：`CTX_WINDOW_TURNS` 默认 **10**；非法/非正 → 回退 10 + `[ctx-config]` | Q1 / AC-W3 / AC-P1 |
| D2 | Settings：`CTX_SUMMARY_MAX_CHARS` 默认 **2000**；非法/非正 → 回退 2000 + `[ctx-config]` | Q3 / AC-S1 |
| D3 | Settings：`CTX_SUMMARY_TIMEOUT_MS` 默认 **8000**；非法/非正 → 回退 8000 | E-1 / AC-S3 |
| D4 | Settings：`CTX_MEMORY_TTL_SECONDS` 默认 **2592000**（30 天）；非法/非正 → 回退默认 + `[ctx-config]` | Q4 / AC-L3 / AC-P1 |
| D5 | Settings：`CTX_MEMORY_MIN_SCORE` 默认 **0.7**；非法/越界∉[0,1] → 回退 0.7 + `[ctx-config]`；**仅作写入门**，不改 `route_human_node` 的 0.7 | Q6 / AC-Q1 / BR-7 |
| D6 | Settings：`CTX_MEMORY_WRITE_WITHOUT_SCORE` 默认 **false**；无 `evaluate_score` 时默认不写 | Q7 / B-7 |
| D7 | 新建 **`utils/context_budget.py`**：纯函数 `iter_turns` / `split_window` / `pack_short_context` / `normalize_memory_text`；单测无 LLM | AC-W1/W2 / AC-D1 |
| D8 | **一轮** = 一次 Human 起，至下一 Human 前（含其间 Tool/AI）；窗口按「Human 起始轮」计数 | Q2 |
| D9 | 状态字段：**必须**含 `session_summary: str \| None`、`ctx_budget_applied: bool`（prepare 成功裁剪后置 `True`）、`skip_long_term_memory: bool`（短路径节点置 `True`，默认/其它路径 `False` 或不写） | AC-S1 / AC-W1 / AC-Q2 / D19 |
| D10 | 新建图节点 **`prepare_context_node`**（`graph/prepare_context_node.py`）：在 `process_input` **之后**、`intent_node` **之前**执行；写摘要、将 `messages` **裁成**「摘要 SystemMessage（若有）+ 最近 N 轮原文」写入状态 | AC-W1 / AC-S1 / B-4 |
| D11 | Checkpointer 中持久化的即裁剪后的 `messages`（有界）；**禁止**无限全量原文进后续 LLM；完整无限历史不作为本迭代持久化策略 | BR-1 / AC-S2 |
| D12 | 摘要器协议 **`ContextSummarizer`**：生产 `LlmContextSummarizer`（`get_llm()`）；测试 **`FakeContextSummarizer`** 可注入；超时用 D3；Validate 以 Fake **必过**、实 LLM **非**硬门禁（同 D26） | AC-S1 / AC-S3 / D26 |
| D13 | 摘要失败：保留**上次成功** `session_summary`（若有）+ 最近 N 轮；无上次摘要则仅 N 轮；日志 **`[ctx-summary-degraded]`**；禁止回退全量原文 | AC-S3 / E-1 / E-6 |
| D14 | 摘要文本超 `CTX_SUMMARY_MAX_CHARS` → 截断尾部并加 `…`；空/纯空白摘要视为失败走 D13 | E-6 / D2 |
| D15 | 历史轮次 ≤ N：不调用摘要器；`session_summary` 可保留旧值但不强制更新 | B-1 |
| D16 | 双入口：`workflow.py` / `workflow_gradio.py` 均挂 `prepare_context_node` + `wrap_node`；边：`process_input → prepare_context → intent_node → …` | AC-I2 / Intent 并存 |
| D17 | LLM 生成节点（first/second/third/fourth）继续读 `state["messages"]`（已由 prepare 裁剪）；**不**再传入未裁剪全量 | AC-W1/W2 |
| D18 | 长期记忆门面新建 **`utils/long_term_memory.py`**：`should_write_long_term` + `write_long_term` + `build_context_time_filter`；`save_context` 仅保留底层 insert，业务门禁走门面 | AC-Q1/Q2 / AC-D1 / AC-L* |
| D19 | 写入前置门禁顺序（唯一）：① 若 `state.skip_long_term_memory is True`（由 `chitchat_node`/`clarify_node`/`refuse_node`/`web_disabled_node` 返回时置位）→ 跳过 + `[ctx-memory-skip] reason=short_path`；② 无分且开关 false → 跳过 `reason=no_score`；③ `score < min` → 跳过 `reason=low_score`；④ 去重命中未过期 → **仅按 D22**；⑤ 通过则 insert | AC-Q1/Q2 / BR-6 |
| D20 | TTL 检索：在既有 `build_user_eq_filter(user)` 上 **AND** `timestamp >= (now_ms - ttl_ms)`；过期条目不得进入 `search_context` 命中列表 | AC-L1/L2 / AC-I1 |
| D21 | **不改** Filter 安全构造器；仅组合时间下界表达式（整型毫秒，非用户字符串拼接） | Jail/Filter 并存 |
| D22 | 去重：`normalize_memory_text` 后全文相等；查同 user 且未过期候选（Fake：内存表；生产：查询后客户端比对）。命中则：**不新增行**，且 **刷新** 该条 `timestamp=now`（有效条数不增、TTL 从刷新起算）；判定失败 → **跳过写入**（不 insert）+ `[ctx-memory-skip] reason=dedup_error` | Q5 / AC-D1 / E-3 |
| D23 | `session_id`：可得时写入 `message_type` 格式 **`AIMessage|{session_id}`**；缺省仍为 `AIMessage`；隔离验收硬条件仍为 user 过滤 | Q9 |
| D24 | 写失败不阻断用户可见回答；日志 `[ctx-memory-degraded]`；不得在 UI 宣称已记住 | E-2 |
| D25 | CLI/Gradio 写入口统一调用 `write_long_term(...)`，禁止一端裸 `async_insert` 绕过门禁 | AC-I2 / AC-Q* |
| D26 | 测试：Fake 摘要器 + Fake 长期存储 **必过**；真实 LLM 摘要 / 真实 Milvus TTL 冒烟 **非**合入硬门禁 | DoD |
| D27 | CONFIG + `.env.example` 文档化全部 CTX_*；日志前缀：`[ctx-config]` / `[ctx-summary]` / `[ctx-summary-degraded]` / `[ctx-memory-skip]` / `[ctx-memory-degraded]` | AC-C1 / §3.6 |
| D28 | 不改：评估路由 0.7、人审、Jail、Filter、Checkpointer、Intent 表、top_k | OoS / BR-7 |

---

## 0.1 架构师速览（≤5 分钟）

| 项 | 一句话 |
|----|--------|
| 短记忆 | `prepare_context_node`：超额则摘要 + 裁剪 messages 为「摘要 + 最近 N 轮」 |
| 长记忆 | `write_long_term`：短路径/分数/去重门禁；`search_context` 加 TTL 时间过滤 |
| 配置 | `CTX_WINDOW_TURNS=10`，`CTX_MEMORY_TTL_SECONDS=2592000`，`CTX_MEMORY_MIN_SCORE=0.7` |
| 测试 | FakeSummarizer + FakeMemoryStore；实网非硬门禁 |

---

## 1. 目标与非目标

### 1.1 目标

有界短期上下文（窗口+摘要）；长期记忆 TTL/去重/质量/短路径门禁；用户隔离；双入口一致；参数外置。

### 1.2 非目标

与 Spec §8 一致：无中间件 Registry、无 provenance 产品、无 GraphRAG、不改评估人审 Jail Filter CHK Intent。

---

## 2. 技术选型（全部已锁定）

| 决策 | 选型（终稿） | 理由 |
|------|----------------|------|
| 短上下文裁剪时机 | 独立 `prepare_context_node` 挂在 intent 前 | 后续意图与生成共用有界 messages |
| 摘要 | LLM + Fake 注入 | 可测 |
| 长期存储 | 既有 `t_context_collection` + 门面 | 少迁移；TTL 用 timestamp |
| 去重 | 规范化全文相等 | Q5 |
| 质量门 | 独立 Settings 门槛默认 0.7 | 不改路由语义 |
| 测试 | Fake 替身 | D26 |

**明确不引入：** 本迭代精确 token 门禁、向量相似度去重、强制改表加 session 列、物理删除过期行（过滤即可）。

---

## 3. 架构

### 3.1 逻辑结构

```
START
  → process_input
  → prepare_context_node     # D10–D15：摘要 + 裁剪 messages；写 session_summary
  → intent_node → route_by_intent → …
        ├─ 短路径节点 → END          # 默认不 write_long_term（D19①）
        └─ 长路径 … → evaluate → …
              └─ 入口层成功结束后：write_long_term（D18/D25）

search_context:
  filter = user_eq AND timestamp >= now - ttl   # D20
```

### 3.2 `pack_short_context` 结果形态

| 片段 | 条件 |
|------|------|
| `SystemMessage` 前缀「会话摘要：…」 | `session_summary` 非空 |
| 最近 ≤ N 轮 messages（含工具消息） | 始终 |

### 3.3 写入决策真值表（锁定）

| 条件 | 动作 |
|------|------|
| `skip_long_term_memory=True`（四短路径节点置位，含 web_disabled） | skip `short_path` |
| `evaluate_score is None` 且开关 false | skip `no_score` |
| `score < CTX_MEMORY_MIN_SCORE` | skip `low_score` |
| 规范化正文与未过期条目相等 | **不新增** + **刷新 timestamp**（D22） |
| 其它 | insert（user、timestamp；session 可得则写入 message_type） |

---

## 4. 配置

| 变量 | 默认 | 说明 |
|------|------|------|
| `CTX_WINDOW_TURNS` | `10` | 滑动窗口轮次 |
| `CTX_SUMMARY_MAX_CHARS` | `2000` | 摘要最大字符 |
| `CTX_SUMMARY_TIMEOUT_MS` | `8000` | 摘要超时 |
| `CTX_MEMORY_TTL_SECONDS` | `2592000` | 长期记忆 TTL |
| `CTX_MEMORY_MIN_SCORE` | `0.7` | 写入质量门槛 |
| `CTX_MEMORY_WRITE_WITHOUT_SCORE` | `false` | 无评估分是否允许写 |

---

## 5. 代码接触面

| 路径 | 变更 |
|------|------|
| `utils/settings.py` | CTX_* 字段与校验 |
| `utils/context_budget.py` | **新建** 窗口/打包/规范化 |
| `utils/long_term_memory.py` | **新建** 写入门禁 + TTL 过滤片段 |
| `graph/prepare_context_node.py` | **新建** 节点 |
| `graph/my_state.py` | `session_summary` 等 |
| `graph/workflow.py` / `workflow_gradio.py` | 挂 prepare；写入口改 `write_long_term` |
| `graph/tools.py` | `search_context` 组合 TTL 过滤 |
| `graph/save_context.py` | 底层 insert 可接受 message_type；业务门禁外移 |
| `docs/CONFIG.md` / `.env.example` | 文档 |
| `tests/test_ctx_*.py` | AC 单测 |

---

## 6. 逐条验收标准覆盖

### 6.1 短期滑动窗口

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-W1** | `prepare_context_node` 裁剪后 messages 仅含摘要（可选）+ ≤N 轮；超额原文不进入 | **单测** `split_window`/`pack` + 节点 Fake |
| **AC-W2** | 窗口内轮次消息完整保留、顺序不变 | **单测** 断言最近 N 轮 Human/AI 正文 |
| **AC-W3** | `CTX_WINDOW_TURNS` 外置；改 N' 后 pack 按 N' | **单测** settings + pack |

### 6.2 摘要

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-S1** | 超额调用 Summarizer；写 `session_summary`；pack=摘要+N 轮 | **单测** FakeSummarizer |
| **AC-S2** | 再次超额仍 pack 有界；不恢复全量 | **单测** 两轮超额 |
| **AC-S3** | 摘要抛错/超时 → D13 有界 + `[ctx-summary-degraded]` | **单测** Fake 抛错 + caplog |

### 6.3 长期记忆 TTL

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-L1** | Fake 存储未过期条目 + user 过滤可命中 | **单测** FakeMemory |
| **AC-L2** | `timestamp < cutoff` 被 TTL 表达式滤掉 | **单测** 时间过滤纯函数 + Fake 检索 |
| **AC-L3** | 改 `CTX_MEMORY_TTL_SECONDS` 改变 cutoff | **单测** settings + cutoff |

### 6.4 去重与质量

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-D1** | 二次同文不增条数 | **单测** Fake 计数 |
| **AC-Q1** | score&lt;门槛 skip + 日志 | **单测** `should_write` |
| **AC-Q2** | 四短路径节点置 `skip_long_term_memory` → skip | **单测** 含 web_disabled |

### 6.5 隔离与一致性

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-I1** | 继续 `build_user_eq_filter`；Fake 跨 user 不命中 | **单测** + 既有 filter 测 |
| **AC-I2** | 双入口同源 prepare + `write_long_term`；源码门禁 | **源码单测** |

### 6.6 配置与失败

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-C1** | CONFIG + `.env.example` 列齐 CTX_* | **文档审查** + rg |
| **AC-P1** | 非法回退默认 + `[ctx-config]`；问答可继续 | **单测** settings |

### 6.7 边界 / 异常挂钩

| Spec | 挂钩 |
|------|------|
| B-1…B-9 | D15 / D13 / D8 / D16 / D24 / D22 / D6 / 观测 NoOp / 多模态同轮计数 |
| E-1…E-6 | D13 / D24 / D22 / D20 读失败降级 / D1–D5 / D14 |

---

## 7. 实施阶段（供 Tasks 拆分）

| 阶段 | 内容 | 对应 AC |
|------|------|---------|
| P1 | Settings CTX_* + context_budget 纯函数 | W3, C1, P1, W1/W2 基础 |
| P2 | prepare_context_node + Fake 摘要 + 状态字段 | S1–S3, W1–W2 |
| P3 | 双 workflow 挂载 prepare | I2, Intent 并存 |
| P4 | long_term_memory 门禁 + save/search TTL | L1–L3, D1, Q1–Q2, I1 |
| P5 | 双入口写路径统一 + 源码门禁 | I2, Q2 |
| P6 | CONFIG/.env + 全量回归 | C1, DoD |

---

## 8. 风险与回滚

| 风险 | 缓解 |
|------|------|
| 裁剪 messages 影响人审恢复可读性 | 保留摘要+N 轮足够续聊；B-4 仍有界 |
| Milvus 无 session 列 | D23 message_type 编码；隔离靠 user |
| 去重需读后比 | Fake 单测硬门禁；生产失败 skip（E-3） |
| 摘要 LLM 成本 | 仅超额调用；Fake 门禁 |

回滚：去掉 prepare 边并恢复裸 insert（不推荐）；配置增大 N / TTL 可运维缓解。

---

## 9. 完成定义（DoD）

- [ ] §6 每条 AC 有自动化证据或文档审查证据  
- [ ] Fake 摘要 + Fake 记忆测必绿  
- [ ] 全量 pytest 回归（含 jail/filter/langfuse/checkpointer/intent）绿  
- [ ] 双入口源码门禁绿  
- [ ] CONFIG / `.env.example` 含 CTX_*  
- [ ] 实 LLM/实 Milvus 冒烟非硬门禁  

---

## 10. Plan 通过标准（三项核验 · v1.0.1）

| # | 标准 | 结果 | 说明 |
|---|------|------|------|
| 1 | Spec 每条 AC 均能在 Plan 找到对应设计 | **通过** | §6 覆盖 W1–W3、S1–S3、L1–L3、D1、Q1–Q2、I1–I2、C1、P1（16/16） |
| 2 | 无「待定」或并行可选方案——决策已拍板 | **通过**（v1.0.1 修复后） | 已关：D9 可选字段；D19/D22「跳过或刷新」；短路径与 AC-Q2 对齐 |
| 3 | 任意两设计决策无矛盾 | **通过**（v1.0.1 修复后） | 去重唯一动作=不增行+刷新 TS；写入门 0.7 ≠ 改评估路由；prepare 裁剪与 D11 有界一致 |

附加：不改 Spec AC 原文 ✅；与 Jail/Filter/CHK/Intent 并存（D21/D28）✅。

---

## 11. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 Locked；逐条覆盖 Spec v1.1.0 全 AC |
| 1.0.1 | 2026-12-14 | 三项核验：锁 D9/D19/D22；web_disabled 短路径门禁 |
| 1.0.2 | 2026-12-14 | D9 补 `skip_long_term_memory` 状态字段 |

---

**下一步（SDD）：** 按 `docs/tasks-context-memory.md`（T01–T12）检查后 Implement → Validate。
