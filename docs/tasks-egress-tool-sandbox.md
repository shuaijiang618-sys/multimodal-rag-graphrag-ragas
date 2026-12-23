# Tasks：Egress Proxy + 工具超时/配额

| 项 | 内容 |
|----|------|
| 任务清单 ID | TASKS-EGRESS-TOOL-SANDBOX-001 |
| 版本 | **1.0.1** |
| 对应 Plan | `docs/plan-egress-tool-sandbox.md` **v1.0.2（Locked）** |
| 对应 Spec | `docs/spec-egress-tool-sandbox.md` **v1.1.0（Clarified）** |
| 约定 | 每任务 ≤3 个文件；仅实现 Plan 已写方案；禁止改评估路由阈值/人审语义/Jail/Filter/Checkpointer/Intent/CTX/入口限流；不覆盖其它 `docs/tasks*.md`；不引入独立代理进程 |
| 路径前缀 | 代码相对 `代码/Multimodal_RAG/`；文档相对仓库 `docs/`；`.env.example` 在包根 |

**执行顺序：** 按 Task ID 数字序；有依赖须先完成依赖。

**阶段对照：** T01 → Plan P1；T02 → P2；T03–T04 → P3；T05–T06 → P4；T07 → P5；T08 → P6。

---

## Task T01 — Settings EGRESS_/TOOL_* 配置

**任务名称：** 扩展 Settings 支持出站名单、工具超时/配额/输出上限/并发与搜索主机  

**计划依据：** Plan D1–D5、D16、D24、§4；Spec AC-C1、AC-C2  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/settings.py`
2. `代码/Multimodal_RAG/tests/test_settings_egress_tool.py`（新建）

**实施内容：**
- 新增字段与默认：`EGRESS_ALLOWLIST=""`（空字符串）、`EGRESS_WEB_SEARCH_HOST=open.bigmodel.cn`、`TOOL_TIMEOUT_MS=15000`、`TOOL_QUOTA_USER_MAX=20`、`TOOL_QUOTA_WINDOW_SECONDS=60`、`TOOL_OUTPUT_MAX_BYTES=65536`、`TOOL_GLOBAL_CONCURRENCY=4`。
- 数值非法/非正：回退各自默认 + `[egress-config]` 告警。
- `EGRESS_ALLOWLIST` / `EGRESS_WEB_SEARCH_HOST`：空 host 回退默认 host；allowlist 保持原文字符串供 policy 解析（空=deny-all 语义在 T02）。
- 单测：默认、合法覆盖、非法数值回退。

**完成标准：**
- `get_settings()` 可读上述字段；单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_egress_tool.py -q
```

**禁止扩展范围：**
- 禁止实现 egress_policy / tool_sandbox / 改 my_search。
- 禁止改 RATE_/DEP_/INTENT_/CTX_* 语义。

---

## Task T02 — egress_policy 出站允许名单

**任务名称：** 实现主机允许名单解析、匹配与 fail-closed 断言  

**计划依据：** Plan D6–D9、D24、D25；Spec AC-E1、AC-E2、AC-E3、AC-C2  

**依赖任务：** T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/egress_policy.py`（新建）
2. `代码/Multimodal_RAG/tests/test_egress_policy.py`（新建）

**实施内容：**
- `parse_allowlist(raw)`：仅逗号分隔；strip；非法规则（非精确且非 `*.suffix`）告警忽略 + `[egress-config]`。
- `host_allowed(host, rules)`：小写；精确或 `*.example.com`（含 apex 与子域）；空 rules → False（deny-all）。
- `assert_egress_allowed(host)`：读 settings 名单；不匹配抛 `EgressDeniedError`；内部异常 → `EgressDeniedError(reason=policy_fault)` + `[egress-deny] … fault`。
- 导出固定文案常量 `EGRESS_DENY_USER_MESSAGE = "出站目标不在允许名单，工具调用被拒绝。"`。
- 单测：名单外拒绝；名单内精确/`*.` 放行；空名单 deny-all；fault fail-closed；非法规则忽略。

**完成标准：**
- 模块可 import；E1/E2/E3 相关单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_egress_policy.py -q
```

**禁止扩展范围：**
- 禁止引入代理进程 / iptables / Redis。
- 禁止本任务改 `tools.py`。

---

## Task T03 — truncate_output 与配额/并发原语

**任务名称：** 实现输出截断纯函数与 ToolSandbox 配额/并发原语（不含 `run_tool`）  

**计划依据：** Plan D10、D12、D13、D15；Spec AC-O1、AC-Q1、AC-Q2、AC-K1  

**依赖任务：** T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/tool_sandbox.py`（新建）
2. `代码/Multimodal_RAG/tests/test_tool_sandbox_primitives.py`（新建）

**实施内容：**
- `truncate_output(text, max_bytes)`：UTF-8；超限截断至 ≤M 且含后缀 `…[tool-output-truncated]`（标记计入预算）；恰好 =M 不截断；打 `[tool-output-limit]`。
- `ToolSandbox`：可 `reset_for_tests(...)`；滑动窗口按 user 计数；`BoundedSemaphore` 非阻塞；超额抛 **`ToolQuotaExceeded`**；并发失败抛 **`ToolConcurrencyExceeded`**（Plan D12/D13）。
- **本任务不实现 `run_tool`**（留给 T04）。
- 单测：截断；=M 通过；配额 R+1；A/B 隔离；并发 K+1。

**完成标准：**
- 原语可测全绿；无实网调用。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_tool_sandbox_primitives.py -q
```

**禁止扩展范围：**
- 禁止本任务改 `my_search`。
- 禁止实现企业代理。

---

## Task T04 — ToolSandbox.run_tool 完整编排

**任务名称：** 实现 `run_tool`：egress → 配额 → 并发 → min 超时 resilient → 截断  

**计划依据：** Plan D11、D14、D20、D21；Spec AC-T1、AC-E1、AC-Q1、AC-K1、AC-O1、AC-P3  

**依赖任务：** T02、T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/tool_sandbox.py`
2. `代码/Multimodal_RAG/tests/test_tool_sandbox_run_tool.py`（新建）

**实施内容：**
- `run_tool(user_id, tool_name, fn, *, egress_host) -> str` 严格按 D11 顺序。
- `timeout_ms = min(TOOL_TIMEOUT_MS, DEP_TIMEOUT_WEB_MS)`；`resilient_call` 包 `fn`；`EgressDeniedError` 不重试。
- 捕获后仅返回 Plan §3.2 固定文案；超时打 `[tool-timeout]`。
- `finally` 释放并发票。
- 单测：Fake 慢函数超时；名单拒绝；配额；并发；成功后截断；文案无密钥子串。

**完成标准：**
- `run_tool` 行为符合 D11；单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_tool_sandbox_run_tool.py -q
```

**禁止扩展范围：**
- 禁止改 path_jail / workflow interrupt。
- 禁止把实网智谱设为硬门禁。

---

## Task T05 — my_search 挂载 run_tool

**任务名称：** 将联网搜索工具改为经 ToolSandbox.run_tool 出站  

**计划依据：** Plan D16、D18、D11、D25；Spec AC-E*、AC-S1、AC-T1、B-1  

**依赖任务：** T04  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/tools.py`
2. `代码/Multimodal_RAG/tests/test_egress_my_search_wire.py`（新建）

**实施内容：**
- `enable_web_search` 为假：返回既有未启用文案，**不**调用 `run_tool`。
- 为真：`run_tool(user_id, "my_search", fn=_zhipu_body, egress_host=settings.egress_web_search_host)`。
- `user_id` 锁定（Plan **D26**）：`my_search` 增加可选参数 `user_name: str = "ZS"`；配额主体用该值；工具内不做 Filter 校验。
- **禁止**在 `run_tool` 外再直接 `get_zhipu_client().web_search...`。
- 源码门禁：`my_search` 含 `run_tool`；直连 web_search 仅出现在传入 `fn` 的闭包内。

**完成标准：**
- 挂载完成；源码门禁测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_egress_my_search_wire.py -q
```

**禁止扩展范围：**
- 禁止改 `search_context` / 嵌入 / LLM 为强制沙箱集（Plan D17）。
- 禁止削弱 Filter。

---

## Task T06 — 双入口共用与安全文案门禁

**任务名称：** 断言 CLI/Gradio 共用 my_search 且固定拒绝文案无密钥  

**计划依据：** Plan D18、D20；Spec AC-S1、AC-P3  

**依赖任务：** T05  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_egress_dual_entry_gates.py`（新建）

**实施内容：**
- 源码：`workflow.py` 与 `workflow_gradio.py` 均从 `graph.tools` 使用同一 `my_search`（经 `web_tools` 列表亦可，但符号同源）。
- 断言 Plan 固定文案常量（egress/quota/concurrency/timeout）存在且不含 `api_key`/`password`/`sk-`。
- 本任务仅测试文件；失败则回报由 T05 回修。

**完成标准：**
- 门禁单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_egress_dual_entry_gates.py -q
```

**禁止扩展范围：**
- 禁止本任务改生产代码。
- 禁止引入第二套搜索工具实现。

---

## Task T07 — CONFIG 与 .env.example 文档化

**任务名称：** 文档化全部 EGRESS_/TOOL_* 配置项  

**计划依据：** Plan D23；Spec AC-C1  

**依赖任务：** T01  

**允许修改的文件：**
1. `docs/CONFIG.md`
2. `代码/Multimodal_RAG/.env.example`

**实施内容：**
- 列出 `EGRESS_ALLOWLIST`、`EGRESS_WEB_SEARCH_HOST`、全部 `TOOL_*` 默认与含义。
- 说明：空名单 deny-all；host 必须被名单匹配才得出站成功；应用层门禁非企业代理。
- 不写入真实密钥。

**完成标准：**
- rg 可核对键存在。

**验证命令：**
```bash
rg -n "EGRESS_ALLOWLIST|EGRESS_WEB_SEARCH_HOST|TOOL_TIMEOUT_MS|TOOL_QUOTA_|TOOL_OUTPUT_MAX|TOOL_GLOBAL_CONCURRENCY" "docs/CONFIG.md" "代码/Multimodal_RAG/.env.example"
```

**禁止扩展范围：**
- 禁止写入真实 API Key。
- 禁止大改无关 CONFIG 章节语义。

---

## Task T08 — 并存门禁、组合验收与全量回归

**任务名称：** Jail/人审并存断言 + AC 组合测 + 全量 pytest  

**计划依据：** Plan §9 DoD、D19、D22；Spec AC-P1、AC-P2、§5  

**依赖任务：** T01–T07  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_egress_ac_combo.py`（新建或仅测）
2. `代码/Multimodal_RAG/utils/tool_sandbox.py`（仅纯编码修复）
3. `代码/Multimodal_RAG/graph/tools.py`（仅纯编码修复）

**实施内容：**
- 源码断言：未削弱 `path_jail` 允许根逻辑；`interrupt_before` 仍在双 workflow。
- 组合：空名单拒绝；名单+host 匹配可 Fake 成功；文案安全。
- 跑 `tests/test_settings_egress_tool.py`、`test_egress_*.py`、`test_tool_sandbox_*.py`。
- 全量 `tests/`；失败仅纯编码修复；Spec/Plan 缺口停止上报。
- 实网智谱**非**硬门禁。

**完成标准：**
- 本能力单测与全量 pytest 全绿；P1/P2 门禁绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_egress_tool.py tests/test_egress_*.py tests/test_tool_sandbox_*.py -q
cd "代码/Multimodal_RAG" && python -m pytest tests/ -q
```

**禁止扩展范围：**
- 禁止借回归重构无关模块。
- 禁止实现 OS 透明代理产品。

---

## 任务依赖图（DAG）

```
T01 ──► T02 ──┐
 │            ├──► T04 ──► T05 ──► T06 ──┐
 └──► T03 ────┘                          ├──► T08
 T01 ──────────────────► T07 ────────────┘
```

---

## 与 Spec AC 映射

| Spec AC | 主要任务 |
|---------|----------|
| AC-E1 | T02、T04、T05 |
| AC-E2 | T02、T04、T05、T08 |
| AC-E3 | T02、T04 |
| AC-T1 | T04 |
| AC-Q1 | T03、T04 |
| AC-Q2 | T03、T04 |
| AC-O1 | T03、T04 |
| AC-K1 | T03、T04 |
| AC-C1 | T01、T07 |
| AC-C2 | T01、T02、T08 |
| AC-S1 | T05、T06 |
| AC-P1 | T08 |
| AC-P2 | T08 |
| AC-P3 | T04、T06、T08 |

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版 T01–T08，对齐 Plan v1.0.1 |
| 1.0.1 | 2026-12-14 | 三项检查：锁死 T03 范围/异常名；对齐 Plan D26 |

---

## 三项检查记录（v1.0.1）

| # | 检查项 | 结果 |
|---|--------|------|
| 1 | 每项含计划依据、依赖任务、文件范围（允许修改的文件）、完成标准、验证命令 | **通过**（T01–T08） |
| 2 | 依赖为有向无环 | **通过**（见 DAG；无环） |
| 3 | 技术方案均可追溯 Spec/Plan | **通过**（v1.0.1 + Plan v1.0.2 D26） |

---

## Implement 记录

| 项 | 内容 |
|----|------|
| 状态 | **T01–T08 完成** |
| 证据 | egress/sandbox 单测绿；全量 pytest **242 passed**（修 Rate 源码门禁适配 `run_tool`） |

---

**下一步（SDD）：** Validate（对照 Spec AC 出报告）。
