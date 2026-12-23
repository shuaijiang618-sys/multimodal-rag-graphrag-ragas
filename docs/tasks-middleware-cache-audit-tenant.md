# Tasks：中间件栈（缓存 / 审计 / 多租户）

| 项 | 内容 |
|----|------|
| 任务清单 ID | TASKS-MIDDLEWARE-CACHE-AUDIT-TENANT-001 |
| 版本 | **1.0.1** |
| 对应 Plan | `docs/plan-middleware-cache-audit-tenant.md` **v1.0.3（Locked）** |
| 对应 Spec | `docs/spec-middleware-cache-audit-tenant.md` **v1.1.0（Clarified）** |
| 约定 | 每任务 **≤3 个文件**；仅实现 Plan 已写方案；禁止改评估路由阈值/人审语义/Jail/Filter/CHK/Intent/CTX 窗口算法/入口限流阈值/Egress/Registry/建库 Worker；不覆盖其它 `docs/tasks*.md`；不引入 Redis/外部审计平台 |
| 路径前缀 | 代码相对 `代码/Multimodal_RAG/`；文档相对仓库 `docs/`；`.env.example` 在包根 |

**执行顺序：** 按 Task ID 数字序；有依赖须先完成依赖。

**阶段对照：** T01→P1；T02→P2；T03→P3；T04→P4；T05→P5；T06–T08→P6；T09–T10→P7。

---

## Task T01 — Settings MW_* 配置

**任务名称：** 扩展 Settings 支持租户强制、缓存开关/TTL、审计开关  

**计划依据：** Plan D1–D4、§4；Spec AC-D1  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/settings.py`
2. `代码/Multimodal_RAG/tests/test_settings_middleware.py`（新建）

**实施内容：**
- 新增：`MW_TENANT_REQUIRED=true`、`MW_CACHE_ENABLED=true`、`MW_CACHE_TTL_SECONDS=60`、`MW_AUDIT_ENABLED=true`。
- 布尔解析按 Plan D1（缺省/空→true；真假字面量表；其它→true + `[mw-config]`）。
- `MW_CACHE_TTL_SECONDS`：非法/非正 → 60 + `[mw-config]`。
- 单测：默认、合法覆盖、非法回退、布尔 false 可关闭。

**完成标准：**
- `get_settings()` 可读上述字段；单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_middleware.py -q
```

**禁止扩展范围：**
- 禁止实现 cache/audit/middleware 模块。
- 禁止改 RATE_/INGEST_/EGRESS_* 语义。

---

## Task T02 — tenant_context 与 scoped_user

**任务名称：** 实现租户校验、作用域用户键与请求 contextvars  

**计划依据：** Plan D5、D6、D7、D19（contextvars）、D21、D25②、D26；Spec AC-T1、AC-T2  

**依赖任务：** T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/tenant_context.py`（新建）
2. `代码/Multimodal_RAG/tests/test_tenant_context.py`（新建）

**实施内容：**
- `TenantRejectedError`（`user_message`=`缺少租户标识，无法处理请求。`）。
- `validate_tenant_id`：规则对齐 `validate_user_id`；空/缺失抛错。
- `scoped_user_id(tenant_id, user_id) -> "{tenant}__{user}"`（总长≤64，兼容 filter_safety）。
- `contextvars`：`set_request_context(tenant_id, request_id)` / `get_tenant_id()` / `reset_request_context`（或等价 token reset）。
- 单测：合法/非法 tenant；scoped 互不串字面量（D25②）；文案固定。

**完成标准：**
- 模块可 import；单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_tenant_context.py -q
```

**禁止扩展范围：**
- 禁止改 `path_jail` / Milvus schema。
- 禁止本任务改 `qa_entry` / workflow。

---

## Task T03 — qa_cache 进程内 TTL 缓存

**任务名称：** 实现含租户键的问答结果短 TTL 缓存  

**计划依据：** Plan D8–D11、D25①；Spec AC-C1、AC-C2、AC-C3、AC-C4  

**依赖任务：** T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/qa_cache.py`（新建）
2. `代码/Multimodal_RAG/tests/test_qa_cache.py`（新建）

**实施内容：**
- 进程内 dict + 锁；`get/set/clear/reset_for_tests(ttl_seconds=None, fault=False)`。
- 键 = sha256(tenant + `\0` + user + `\0` + modality + `\0` + normalized_query)；normalize=`strip`+空白压缩。
- modality ∈ `{text, multimodal}`。
- `_fault` 时 get/set 记 `[mw-cache] result=fault` 并表现为 miss/不抛穿。
- 单测：同租户命中；跨租户不命中；过期；fault 降级。

**完成标准：**
- 缓存单测全绿（含 D25①）。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_qa_cache.py -q
```

**禁止扩展范围：**
- 禁止引入 Redis。
- 禁止本任务实现中间件链。

---

## Task T04 — qa_audit 可查询审计缓冲

**任务名称：** 实现环形审计事件缓冲与脱敏  

**计划依据：** Plan D12–D14、D27；Spec AC-A1、AC-A2、AC-A3  

**依赖任务：** T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/qa_audit.py`（新建）
2. `代码/Multimodal_RAG/tests/test_qa_audit.py`（新建）

**实施内容：**
- 环形缓冲容量 1000；`emit` / `list_events` / `reset_for_tests`；尊重 `MW_AUDIT_ENABLED`。
- 动作名：`qa_start`/`qa_end`/`cache_hit`/`cache_miss`/`tool_result`/`human_interrupt`/`audit_degraded`。
- detail 含 `sk-` → 替换 `[redacted]`；日志前缀 `[mw-audit]`。
- 写入失败：降级日志 + 尝试 `audit_degraded`；不阻断调用方。
- 单测：成对事件；脱敏；开关关闭不堆积（或 no-op）。

**完成标准：**
- 审计单测全绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_qa_audit.py -q
```

**禁止扩展范围：**
- 禁止外置 SIEM。
- 禁止本任务改 tool_sandbox。

---

## Task T05 — qa_middleware + qa_entry 挂载

**任务名称：** 实现 D16 中间件链并挂到 run_qa_guarded*  

**计划依据：** Plan D15–D17、D10、D16、D21；Spec AC-T1、AC-T3、AC-C1、AC-A1、AC-A2  

**依赖任务：** T02、T03、T04  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/qa_middleware.py`（新建）
2. `代码/Multimodal_RAG/utils/qa_entry.py`
3. `代码/Multimodal_RAG/tests/test_qa_middleware_chain.py`（新建）

**实施内容：**
- `run_qa_middleware_sync/async`：严格 D16 顺序；`request_id=uuid4().hex`；contextvars set/reset。
- 仅最终成功答案 `cache.set`（排除过载/租户拒绝/依赖不可用固定文案）。
- `run_qa_guarded` / `run_qa_guarded_async`：增加 `tenant_id`/`query`/`modality`；**显式传入 `tenant_id=` 才走 D16**（Plan D28）；双入口必须显式传（D17/D18）。
- 单测：缺租户拒绝；命中缓存+审计；限流拒绝不写缓存；Fake runner 成功写缓存。

**完成标准：**
- 链单测全绿；入口签名已扩展。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_qa_middleware_chain.py -q
```

**禁止扩展范围：**
- 禁止本任务改 workflow 双文件（留给 T06）。
- 禁止削弱 admit 语义。

---

## Task T06 — 双入口传 tenant_id 与 scoped_user

**任务名称：** CLI/Gradio 入口注入 tenant_id、scoped_user，并处理人审审计  

**计划依据：** Plan D18、D20；Spec AC-T1、AC-T3、AC-C3  

**依赖任务：** T05  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow.py`
2. `代码/Multimodal_RAG/graph/workflow_gradio.py`
3. `代码/Multimodal_RAG/tests/test_mw_dual_entry_wire.py`（新建）

**实施内容：**
- 从 `configurable["tenant_id"]` 读取并传入 `run_qa_guarded*` / `admit` 路径的中间件参数；缺省且强制租户时在进图前失败（经中间件文案）。
- 计算并写入 `configurable["scoped_user"]`。
- 检测到人审 interrupt/等待时 `emit(human_interrupt)`，不写成功缓存。
- 源码门禁：两入口均出现 `tenant_id` 与 `scoped_user`（或 `scoped_user_id` 调用）。

**完成标准：**
- 双入口门禁测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_mw_dual_entry_wire.py -q
```

**禁止扩展范围：**
- 禁止复制第二套 StateGraph。
- 禁止改评估 0.7 / Intent 表。

---

## Task T07 — 检索/记忆路径使用 scoped_user

**任务名称：** 工具检索与长期记忆写路径优先使用 scoped_user  

**计划依据：** Plan D6、D18、D25②；Spec AC-T2  

**依赖任务：** T02、T06  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/tools.py`
2. `代码/Multimodal_RAG/graph/save_context.py`
3. `代码/Multimodal_RAG/tests/test_mw_scoped_user_paths.py`（新建）

**实施内容：**
- `search_context`（及同文件内依赖 user 过滤处）：优先 `scoped_user` / config 作用域键，再回退 `user_name`（仅当中间件未启用的兼容，双入口交付态应有 scoped）。
- `save_context` 写入 user 字段使用 scoped（与入口注入一致）。
- 源码/单测：filter 构造含 `tenant__user` 形态；跨租户字面量不串。

**完成标准：**
- 作用域路径测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_mw_scoped_user_paths.py -q
```

**禁止扩展范围：**
- 禁止改 Filter 校验正则语义放宽。
- 禁止改 Milvus schema。

---

## Task T08 — tool_sandbox 工具结果审计

**任务名称：** run_tool 成功/拒绝/超时路径发射 tool_result 审计  

**计划依据：** Plan D19；Spec AC-A1  

**依赖任务：** T04、T02  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/tool_sandbox.py`
2. `代码/Multimodal_RAG/tests/test_mw_tool_audit.py`（新建）

**实施内容：**
- 在 `run_tool` 成功、deny、timeout 等出口 `emit(tool_result, result=…, tenant_id=get_tenant_id()或空)`。
- 无 context 时仍可 emit（tenant 可为空字符串）但不抛穿。
- 单测：调用后 `list_events` 含 `tool_result`。

**完成标准：**
- 工具审计测绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_mw_tool_audit.py -q
```

**禁止扩展范围：**
- 禁止放宽 Egress allowlist。
- 禁止改 TOOL_* 默认数值语义。

---

## Task T09 — CONFIG 文档化 MW_*

**任务名称：** 在 CONFIG 与 .env.example 文档化中间件配置  

**计划依据：** Plan D22、D26；Spec AC-D1  

**依赖任务：** T01  

**允许修改的文件：**
1. `docs/CONFIG.md`
2. `代码/Multimodal_RAG/.env.example`
3. `代码/Multimodal_RAG/tests/test_mw_config_doc.py`（新建）

**实施内容：**
- 文档化四变量默认与含义；注明 `MW_TENANT_REQUIRED=false` 失去强制租户 AC；说明 scoped_user 命名空间变更。
- `.env.example` 增加注释占位。
- 文档 rg 单测。

**完成标准：**
- 文档门禁绿。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_mw_config_doc.py -q
```

**禁止扩展范围：**
- 禁止新增无关 env。
- 禁止改其它配置语义。

---

## Task T10 — 并存门禁与全量回归

**任务名称：** AC-P1/P2 门禁 + 全量 pytest  

**计划依据：** Plan D23、D24、§8 DoD；Spec AC-P1、AC-P2  

**依赖任务：** T06、T07、T08、T09  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_mw_coexist_gates.py`（新建）
2. `代码/Multimodal_RAG/tests/test_mw_ac_combo.py`（新建）

**实施内容：**
- 并存：`interrupt_before`+`human_approval`；`assert_readable_path`；egress/`run_tool`；`route_by_intent`；`submit_job`/`INGEST_` 或 ingest_jobs 仍在；admit/`run_qa_guarded`。
- combo：缺租户拒绝文案；缓存跨租户不命中抽检。
- 全量 pytest；失败仅在本清单允许文件内修，否则停并上报。

**完成标准：**
- 门禁绿；全量 pytest 绿；DoD 可勾。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_mw_coexist_gates.py tests/test_mw_ac_combo.py -q && python -m pytest -q
```

**禁止扩展范围：**
- 禁止实网 LLM 冒烟作硬门禁。
- 禁止削弱 Jail/限流/人审/Egress。
- 禁止无关重构。

---

## 任务总表

| Task | 名称摘要 | 依赖 | 主 AC |
|------|----------|------|-------|
| T01 | Settings MW_* | — | D1 |
| T02 | tenant_context | T01 | T1–T2 |
| T03 | qa_cache | T01 | C1–C4 |
| T04 | qa_audit | T01 | A1–A3 |
| T05 | middleware + qa_entry | T02–T04 | T1/T3/C/A |
| T06 | 双入口 wire | T05 | T1/T3/C3 |
| T07 | scoped_user 路径 | T02,T06 | T2 |
| T08 | tool 审计 | T02,T04 | A1 |
| T09 | CONFIG | T01 | D1 |
| T10 | 并存 + 全量 | T06–T09 | P1–P2、DoD |

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-12-14 | 首版；按 Plan v1.0.1 P1–P7 拆 T01–T10；每任务 ≤3 文件 |
| 1.0.1 | 2026-12-14 | 对齐 Plan D28：显式 `tenant_id=` 才进中间件 |

---

**SDD 状态：** T01–T10 已 Implement；Validate 见 `docs/VALIDATE-middleware-cache-audit-tenant.md`（Pass / 320 pytest）。
