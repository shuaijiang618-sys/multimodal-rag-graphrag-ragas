# Plan：Egress Proxy + 工具超时/配额

| 项 | 内容 |
|----|------|
| 计划 ID | PLAN-EGRESS-TOOL-SANDBOX-001 |
| 版本 | **1.0.2** |
| 状态 | **Locked**（设计决策已拍板，可拆 Tasks） |
| 日期 | 2026-12-14 |
| 对应 Spec | `docs/spec-egress-tool-sandbox.md` **v1.1.0**（SPEC-EGRESS-TOOL-SANDBOX-001，Clarified） |
| 宪法引用 | `docs/constitution.md` §5.3、§5.4、§3.6、§3.7 |
| 前置依赖 | SPEC-CFG-EXT；SPEC-SEC-JAIL-FILTER；SPEC-RATE-RESILIENCE（`resilient_call` / `DEP_TIMEOUT_WEB_MS`）；`graph/tools.py` `my_search`；`safe_error_message` |
| SDD 约束 | **不修改** Spec AC；不覆盖其它 Plan；**不改**评估阈值、人审、Jail、Filter、CHK、Intent、CTX、入口限流语义 |
| 修订说明 | v1.0.2：D26 锁定 my_search.user_name 默认 ZS；v1.0.1 三项验证；v1.0.0 Locked |

---

## 0. 已拍板决策清单（Locked Decisions）

| ID | 决策 | 来源 |
|----|------|------|
| D1 | Settings：`EGRESS_ALLOWLIST` 字符串，**仅逗号**分隔主机规则（strip 每项）；解析后为空 → **deny-all**；非法单条（非精确且非 `*.suffix`）→ 告警忽略该条 + `[egress-config]` | Q1 / Q6 / AC-C1 / AC-C2 |
| D2 | Settings：`TOOL_TIMEOUT_MS` 默认 **15000**；非法/非正 → 回退 15000 + `[egress-config]` | Q2 / AC-T1 |
| D3 | Settings：`TOOL_QUOTA_USER_MAX` 默认 **20**；`TOOL_QUOTA_WINDOW_SECONDS` 默认 **60**；非法回退 + `[egress-config]` | Q3 / AC-Q1 |
| D4 | Settings：`TOOL_OUTPUT_MAX_BYTES` 默认 **65536**；非法/非正回退 65536 + `[egress-config]` | Q4 / AC-O1 |
| D5 | Settings：`TOOL_GLOBAL_CONCURRENCY` 默认 **4**；非法/非正回退 4 + `[egress-config]` | Q5 / AC-K1 |
| D6 | 本迭代 **Egress = 应用层出站门禁**（非 OS/企业透明代理产品）：工具发网前必须调用 D7 的 `assert_egress_allowed(host)`；**不**引入独立代理进程品牌 | Spec §8.1 / §8.7 |
| D7 | 新建 **`utils/egress_policy.py`**：`parse_allowlist(raw) -> list[rule]`；`host_allowed(host, rules) -> bool`；`assert_egress_allowed(host)` 失败抛 `EgressDeniedError`；内部异常 → `EgressDeniedError(reason=policy_fault)` **fail-closed** | AC-E1 / AC-E2 / AC-E3 / BR-9 |
| D8 | 主机匹配（唯一）：小写比较；精确相等；或规则 `*.example.com` 匹配 `example.com` **或** 以 `.example.com` 结尾的子域；IP 字面量仅当名单含**完全相同**字符串时允许 | Q6 / BR-11 |
| D9 | 拒绝文案（固定）：`出站目标不在允许名单，工具调用被拒绝。`；日志 `[egress-deny] host=… result=deny|fault` | AC-E1 / AC-E3 / AC-P3 |
| D10 | 新建 **`utils/tool_sandbox.py`**：`ToolSandbox` 单例；`run_tool(user_id, tool_name, fn, *, egress_host) -> str` 顺序锁定见 D11 | AC-Q* / AC-T1 / AC-K1 / AC-O1 |
| D11 | `run_tool` 顺序（唯一）：① `assert_egress_allowed(egress_host)`；② 用户工具配额滑动窗口；③ 非阻塞获取工具并发票；④ 以 `timeout_ms = min(TOOL_TIMEOUT_MS, DEP_TIMEOUT_WEB_MS)` 经现有 `resilient_call` 执行 `fn`（`EgressDeniedError` **不**进入重试）；⑤ `truncate_output`；⑥ `finally` 释放并发票。联网开关关闭由 **`my_search` 在调用 `run_tool` 之前**返回未启用文案（不进入 sandbox、不记 egress-deny） | B-1 / B-9 / Spec §3.7 |
| D12 | 配额：按 **user** 滑动窗口；第 R+1 次在 sandbox 内抛 `ToolQuotaExceeded`，由 `run_tool` 捕获并**仅返回**固定文案 `工具调用次数已达上限，请稍后再试。`；日志 `[tool-quota]` | AC-Q1 / AC-Q2 |
| D13 | 工具并发：`threading.BoundedSemaphore(K)`；`acquire(blocking=False)` 失败抛 **`ToolConcurrencyExceeded`**，由 `run_tool` 捕获并返回文案 `工具繁忙，请稍后再试。`；日志 `[tool-concurrency]` | AC-K1 |
| D14 | 超时：依赖 `resilient_call`；耗尽/超时由 `run_tool` 映射固定文案 `工具调用超时或暂时不可用，请稍后再试。`；sandbox 层必须打 `[tool-timeout]`（底层可另有 `[dep-timeout]`） | AC-T1 |
| D15 | 输出截断：UTF-8 字节长度 > M 时截断到 ≤M，后缀固定标记 `…[tool-output-truncated]`（标记计入长度预算：先预留标记字节再截断正文）；日志 `[tool-output-limit]` | AC-O1 / BR-10 |
| D16 | **强制覆盖工具**：`graph/tools.py` 的 `my_search`；`egress_host` = Settings.`EGRESS_WEB_SEARCH_HOST`，默认值锁定 **`open.bigmodel.cn`**（可外置）；**禁止**绕过 `run_tool` 直连 | AC-E* / AC-S1 |
| D26 | `my_search` 增加可选参数 **`user_name: str = "ZS"`**（对齐现网 `configurable.user_name` 默认）；`run_tool` 的配额主体使用该值；本工具内不做 Filter 字符集校验 | AC-Q1 / D12 |
| D17 | `search_context` / Milvus / 嵌入 / LLM **不**纳入本迭代工具沙箱强制集（已有 Rate Spec）；本迭代范围外工具出站不强制改造 | Spec 「至少联网搜索」 |
| D18 | 双入口一致：CLI/Gradio 共用同一 `my_search` 实现，无需分叉包装 | AC-S1 |
| D19 | **不**修改 `path_jail` / `interrupt_before` / 评估 0.7 / Intent / CTX | AC-P1 / AC-P2 / BR-7 |
| D20 | 用户可见错误**优先** §3.2 固定模板；仅未预期异常才经 `safe_error_message` 兜底；禁止拼原始异常含密钥 | AC-P3 |
| D21 | 日志前缀：`[egress-config]` / `[egress-deny]` / `[tool-quota]` / `[tool-concurrency]` / `[tool-timeout]` / `[tool-output-limit]` | §3.9 |
| D22 | 测试：Fake allowlist + Fake 慢 fn；**不**要求实网智谱为合入硬门禁 | DoD |
| D23 | CONFIG.md + `.env.example` 文档化全部 EGRESS_/TOOL_* | AC-C1 |
| D24 | `EGRESS_ALLOWLIST` 缺失或仅空白 → 解析为空规则 → deny-all（与「非法名单」同等安全态） | Q7 / AC-C2 |
| D25 | AC-E2 成功出站前提：`EGRESS_WEB_SEARCH_HOST` **必须被** `EGRESS_ALLOWLIST` 规则匹配；仅改 host、名单仍空 → 仍 deny-all | AC-E2 / Q1 |

---

## 0.1 架构师速览（≤5 分钟）

| 项 | 一句话 |
|----|--------|
| 出站 | 应用层 allowlist；空名单 deny-all；fail-closed |
| 工具包装 | `run_tool`：egress → 配额 → 并发 → min(超时) → 截断 |
| 挂载点 | 仅强制 `my_search`（双入口共用） |
| 配置 | `EGRESS_*` + `TOOL_*` |
| 测试 | Fake 名单/慢函数；实网非硬门禁 |

---

## 1. 目标与非目标

### 1.1 目标

工具出站允许名单；联网工具超时/配额/并发/输出截断；双入口行为一致；配置外置；密钥不泄露；不削弱 Jail/人审。

### 1.2 非目标

与 Spec §8 一致：无企业透明代理集群、无 Vault 替换、不重做 Jail、不改 Rate/Intent/CTX 语义。

---

## 2. 技术选型（全部已锁定）

| 决策 | 选型（终稿） | 理由 |
|------|----------------|------|
| Egress | 应用层 host allowlist 门禁 | Spec 行为；OoS 排除代理产品 |
| 域名规则 | 精确 + `*.suffix` | Q6 |
| 工具包装 | `ToolSandbox.run_tool` | 统一顺序可测 |
| 超时 | `min(TOOL_TIMEOUT_MS, DEP_TIMEOUT_WEB_MS)` + `resilient_call` | B-9 更严者 |
| 配额/并发 | 进程内滑动窗口 + BoundedSemaphore | 与 Rate Plan 同构、可测 |
| 输出 | UTF-8 字节截断 + 固定标记 | Q4 / BR-10 |

**明确不引入：** 独立代理进程、Redis 配额、iptables、MITM。

---

## 3. 架构

### 3.1 工具调用

```
my_search(query)
  → enable_web_search? else 未启用文案（不进 sandbox）
  → ToolSandbox.run_tool(user, "my_search", fn=_zhipu_search, egress_host=EGRESS_WEB_SEARCH_HOST)
       → assert_egress_allowed(host)          # D7；host 须在 allowlist（D25）
       → user quota window                    # D12
       → try_acquire tool semaphore           # D13
       → resilient_call(fn, timeout=min(...)) # D11/D14
       → truncate_output                      # D15
       → finally release
```

### 3.2 错误分类（锁定）

| 类别 | 用户文案（固定） |
|------|------------------|
| 出站拒绝/策略故障 | `出站目标不在允许名单，工具调用被拒绝。` |
| 配额 | `工具调用次数已达上限，请稍后再试。` |
| 工具并发满 | `工具繁忙，请稍后再试。` |
| 超时/依赖耗尽 | `工具调用超时或暂时不可用，请稍后再试。` |

---

## 4. 配置

| 变量 | 默认 | 说明 |
|------|------|------|
| `EGRESS_ALLOWLIST` | 空（deny-all） | 逗号分隔；精确或 `*.domain` |
| `EGRESS_WEB_SEARCH_HOST` | `open.bigmodel.cn` | `my_search` 出站主机（可外置） |
| `TOOL_TIMEOUT_MS` | `15000` | 工具超时 |
| `TOOL_QUOTA_USER_MAX` | `20` | 窗口内每用户次数 |
| `TOOL_QUOTA_WINDOW_SECONDS` | `60` | 配额窗口 |
| `TOOL_OUTPUT_MAX_BYTES` | `65536` | 输出 UTF-8 上限 |
| `TOOL_GLOBAL_CONCURRENCY` | `4` | 工具全局并发 |

---

## 5. 代码接触面

| 路径 | 变更 |
|------|------|
| `utils/settings.py` | EGRESS_/TOOL_* 字段与校验 |
| `utils/egress_policy.py` | **新建** 名单解析与断言 |
| `utils/tool_sandbox.py` | **新建** run_tool / 配额 / 并发 / 截断 |
| `graph/tools.py` | `my_search` 改走 `run_tool` |
| `docs/CONFIG.md` / `.env.example` | 文档 |
| `tests/test_egress_*.py` / `test_tool_sandbox_*.py` | AC 单测 |

**不修改：** `path_jail.py`、图 `interrupt_before`、评估路由、Intent/CTX 模块语义。

---

## 6. 逐条验收标准覆盖

### 6.1 出站

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-E1** | `assert_egress_allowed` 名单外抛 `EgressDeniedError`；`my_search` 返回 D9 文案 | **单测** host 不在名单 |
| **AC-E2** | 名单内 + 开关开 + 配额/并发未满 → 门禁放行（下游可 Fake 成功） | **单测** |
| **AC-E3** | `host_allowed` 内部异常 → deny + `[egress-deny] … fault` | **单测** monkeypatch |

### 6.2 超时 / 配额 / 输出 / 并发

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-T1** | `run_tool` 用 `min(TOOL, DEP_WEB)` + Fake 慢函数 | **单测** |
| **AC-Q1** | 窗口 R+1 拒绝 | **单测** |
| **AC-Q2** | A/B 用户字典隔离 | **单测** |
| **AC-O1** | 超长串截断 ≤M 且含 `…[tool-output-truncated]` | **单测** |
| **AC-K1** | 信号量占满第 K+1 拒绝 | **单测** |

### 6.3 配置与一致性 / 并存

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-C1** | CONFIG + `.env.example` | **文档 rg** |
| **AC-C2** | 非法数值回退；空名单 deny-all | **单测** settings + policy |
| **AC-S1** | 唯 `my_search`→`run_tool`；双入口共用 | **源码门禁** |
| **AC-P1** | 不改 path_jail | **源码断言** 无放宽 |
| **AC-P2** | 不改 `interrupt_before` | **源码断言** |
| **AC-P3** | 固定文案；单测无密钥子串 | **单测** |

### 6.4 边界 / 异常挂钩

| Spec | 挂钩 |
|------|------|
| B-1…B-10 | D11 联网关；D8 名单；D14 短超时；D12 边界；D15 =M 通过；短路径不强制；观测无关；入口限流外；min 超时；图像同 B-6 |
| E-1…E-7 | D9 / D7 fail-closed / D14 / D12 / D15 / D1–D5+D24 / 下游失败不绕过名单 |

---

## 7. 实施阶段（供 Tasks 拆分）

| 阶段 | 内容 | 对应 AC |
|------|------|---------|
| P1 | Settings EGRESS_/TOOL_* | C1, C2 |
| P2 | egress_policy + 单测 | E1–E3 |
| P3 | tool_sandbox（配额/并发/截断/超时）+ 单测 | T1, Q1–Q2, O1, K1 |
| P4 | `my_search` 挂载 run_tool + 源码门禁 | E*, S1, P3 |
| P5 | CONFIG / `.env.example` | C1 |
| P6 | 并存门禁（jail/interrupt）+ 组合测 + 全量回归 | P1, P2, DoD |

---

## 8. 风险与回滚

| 风险 | 缓解 |
|------|------|
| 默认空名单导致联网工具全拒 | 文档要求部署写入 allowlist + `EGRESS_WEB_SEARCH_HOST`；测试可注入名单 |
| 与 `DEP_TIMEOUT_WEB_MS` 双重包装 | D11 取 min，禁止无限等 |
| 截断标记挤占预算 | D15 预留标记字节 |

回滚：临时将 `EGRESS_ALLOWLIST` 配业务主机；增大 TOOL_*（不推荐关策略）。

---

## 9. 完成定义（DoD）

- [ ] §6 每条 AC 有自动化或源码门禁证据  
- [ ] egress / sandbox Fake 测必绿  
- [ ] `my_search` 源码门禁绿；interrupt_before / path_jail 未削弱  
- [ ] 全量 pytest 回归绿  
- [ ] CONFIG / `.env.example` 含 EGRESS_/TOOL_*  
- [ ] 实网智谱冒烟非硬门禁  

---

## 10. Plan 通过标准（自检）

| # | 标准 | 结果 |
|---|------|------|
| 1 | Spec 每条 AC 均有对应设计 | **通过**（§6；2026-12-14 人工复核） |
| 2 | 无「待定」或并行可选方案 | **通过**（v1.0.1 已锁死 D1/D12/D16/D20 等软分叉） |
| 3 | 任意两决策无矛盾 | **通过**（D11/架构对齐；D25 消除 E2 与空名单歧义） |
| 4 | 不改 Spec AC 原文 | **通过** |
| 5 | 与既有能力并存 | **通过**（D17/D19） |

---

## 11. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 Locked；逐条覆盖 Spec v1.1.0 |
| 1.0.1 | 2026-12-14 | Plan 三项验证：锁死软分叉；新增 D25 |
| 1.0.2 | 2026-12-14 | Tasks 对齐：D13 异常名；D26 user_name=ZS |

---

**下一步（SDD）：** 按 `docs/tasks-egress-tool-sandbox.md`（T01–T08）Implement → Validate。
