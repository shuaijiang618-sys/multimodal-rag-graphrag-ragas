# Tasks：路径 Jail + 向量库过滤条件参数化（安全）

| 项 | 内容 |
|----|------|
| 任务清单 ID | TASKS-SEC-JAIL-FILTER-001 |
| 版本 | 1.0.0 |
| 对应 Plan | `docs/plan-path-jail-milvus-filter.md` **v1.1.0（Locked）** |
| 对应 Spec | `docs/spec-path-jail-milvus-filter.md` **v1.1.0（Clarified）** |
| 约定 | 每任务 ≤3 个文件；仅实现 Plan 已写方案；禁止改业务路由/评估阈值/检索 top_k；不覆盖 `docs/tasks.md`（配置外置） |
| 路径前缀 | 未特殊说明时，代码路径相对于 `代码/Multimodal_RAG/`；文档相对于仓库 `docs/` |

**执行顺序：** 按 Task ID 数字序；有「依赖任务」的必须先完成依赖。

**阶段对照：** T01–T02 → Plan P1；T03–T06 → P2；T07–T09 → P3；T10–T13 → P4。

---

## Task T01 — Settings 允许根与上传目录字段

**任务名称：** 为允许读根与上传落盘目录扩展 Settings  

**计划依据：** Plan D2、D4、D15、D18、§4；Spec AC-J4、Clarify Q2/Q4  

**依赖任务：** 无（依赖已落地的 cfg-ext Settings）  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/settings.py`
2. `代码/Multimodal_RAG/tests/test_settings_allowed_roots.py`（新建）

**实施内容：**
- 新增字段：`rag_allowed_read_roots`（`RAG_ALLOWED_READ_ROOTS`）、`rag_upload_dir`（`RAG_UPLOAD_DIR`），均可空。
- 提供解析 API（例如 `allowed_read_root_paths()`）：按 **`os.pathsep`** 拆分、`strip`、跳过空段、对每项 `resolve_path`；再与已配置的 `rag_output_path` / `rag_images_path` 合并去重，顺序固定为 OUTPUT → IMAGES → 附加根。
- 提供 `upload_dir_path()`：若 `RAG_UPLOAD_DIR` 非空则 resolve，否则回退 `rag_images_path`。
- 单测：`os.pathsep` 拆分、空串跳过、仅 OUTPUT、三者皆空得到空列表、upload 回退 images。

**完成标准：**
- 上述 API 可 import；单测全部通过。
- 未改动无关 Settings 字段语义。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings_allowed_roots.py -q
```

**禁止扩展范围：**
- 禁止实现 `path_jail` / filter / 改 workflow。
- 禁止重做配置外置或改密钥字段。

---

## Task T02 — 实现 path_jail 与路径单测

**任务名称：** 新建路径 Jail 模块并覆盖 AC-J* / B-3 / B-7  

**计划依据：** Plan D5、D6、D12、D13、D19–D22、§3.2、§6.1、§6.4；Spec AC-J1–J5、B-1–B-3、B-7、E-1、E-2、E-5  

**依赖任务：** T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/path_jail.py`（新建）
2. `代码/Multimodal_RAG/tests/test_path_jail.py`（新建）

**实施内容：**
- 实现 `PathJailError`（含 `code`：`roots_empty` \| `outside_root` \| `not_a_file` \| `not_found` \| `permission`）与用户安全文案（Plan §3.4）。
- 实现 `get_allowed_read_roots()`（读 T01 Settings API）与 `assert_readable_path(path) -> Path`，算法严格按 Plan §3.2 / D19（相对路径按允许根拼接，禁止 cwd-only 放行）。
- 单测必覆盖：AC-J1 根内可读；AC-J2 `..` 逃逸；AC-J3 根外绝对路径；AC-J4 空根；AC-J5 错误/日志无文件正文 sentinel；B-2 目录；B-3 符号链接出根；B-7 相对合法/非法；E-5 可用 chmod 或 mock `PermissionError` 断言 `code=permission`。

**完成标准：**
- `test_path_jail.py` 全部通过。
- 无业务模块挂钩（挂钩留给后续 Task）。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_path_jail.py -q
```

**禁止扩展范围：**
- 禁止修改 `embeddings_utils` / workflow / tools。
- 禁止引入 OS 沙箱或第三方路径库。

---

## Task T03 — image_to_base64 入口接入 Jail

**任务名称：** 在集中读图编码点强制路径 Jail  

**计划依据：** Plan D11、D25、§5、§6.3 AC-C1；Spec AC-J1–J3、AC-C1  

**依赖任务：** T02  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/embeddings_utils.py`
2. `代码/Multimodal_RAG/tests/test_image_to_base64_jail.py`（新建）

**实施内容：**
- 在 `image_to_base64` 读取本地文件前调用 `assert_readable_path`；仅对通过后的路径读盘。
- 越界/非法时抛出 `PathJailError`（不要吞掉后继续读原路径）。
- 单测：临时允许根内合法图可编码；根外路径抛 `PathJailError` 且不产生成功 base64。

**完成标准：**
- 上述单测通过；合法路径行为与 Jail 前一致（仍返回既有元组形态）。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_image_to_base64_jail.py -q
```

**禁止扩展范围：**
- 禁止改 embedding 算法、模型名、向量维度。
- 禁止在本任务改 Gradio 上传逻辑。

---

## Task T04 — workflow 读图路径捕获 Jail 错误

**任务名称：** 非 Gradio 工作流读图失败时输出安全提示  

**计划依据：** Plan D11、§5、§7.1；Spec AC-C1、E-1、US-4  

**依赖任务：** T03  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow.py`

**实施内容：**
- 凡将用户/状态中的本地图片路径送入读图（含经 `image_to_base64` / `transcribe_image` 等）的路径，确保会触发 T03 的 jail。
- 捕获 `PathJailError`，向用户/日志输出 Plan §3.4 安全文案；**不**把越界文件内容送入多模态模型。
- 不改变无关节点的路由与 top_k。

**完成标准：**
- 源码中可见对 `PathJailError` 的处理（或调用已 jail 的 `image_to_base64` 且上层有捕获）。
- 无新增手写绝对路径绕过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -c "from graph import workflow; from utils.path_jail import PathJailError; print('ok', PathJailError)"
```

**禁止扩展范围：**
- 禁止改评估、意图、检索参数。
- 禁止本任务修改 `workflow_gradio.py`（留给 T05）。

---

## Task T05 — Gradio 上传落盘后再读

**任务名称：** Gradio 上传落入配置目录并经 Jail 读取  

**计划依据：** Plan D4、D11、§5、§7.1；Spec Clarify Q4、AC-J1、AC-C1  

**依赖任务：** T03、T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow_gradio.py`

**实施内容：**
- 上传文件先保存到 `upload_dir_path()`（`RAG_UPLOAD_DIR` 或回退 `RAG_IMAGES_DIR`），再将该路径用于后续读图。
- 读图经已 jail 的路径；捕获 `PathJailError`，Gradio 状态展示安全文案。
- **禁止**直接信任系统全局 temp 路径作为最终读盘路径而不落盘到允许目录。

**完成标准：**
- 上传落盘目录取自 Settings API；存在 `PathJailError` 安全提示路径。
- 未引入对任意 `/tmp` 的无条件放行。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -c "import graph.workflow_gradio as w; print('ok')"
```

**禁止扩展范围：**
- 禁止改 Gradio 布局/无关 UI 文案大翻新。
- 禁止实现账号登录体系。

---

## Task T06 — db_operator 读 image_path 前 Jail

**任务名称：** 入库/读图路径打开前强制 Jail  

**计划依据：** Plan D11、§5；Spec AC-J*、AC-C1  

**依赖任务：** T02  

**允许修改的文件：**
1. `代码/Multimodal_RAG/milvus_db/db_operator.py`

**实施内容：**
- 凡本地打开 `image_path`（如转 base64）前调用 `assert_readable_path`。
- 失败则抛出/上抛 `PathJailError`，不读根外文件。

**完成标准：**
- 读盘前存在 jail 调用；无旁路 `open` 未校验路径。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && rg -n "assert_readable_path|PathJailError|image_to_base64" milvus_db/db_operator.py
```

**禁止扩展范围：**
- 禁止改 Milvus schema、插入字段集合、检索 top_k。
- 禁止本任务改 `db_retriever.py` 过滤逻辑。

---

## Task T07 — filter_safety 模块与过滤单测

**任务名称：** 新建用户标识校验与安全过滤构造  

**计划依据：** Plan D1、D3、D7、D8、§3.3、§6.2；Spec AC-F2–F4、B-4、B-5、E-3  

**依赖任务：** 无（可与 T01–T06 并行，但建议在 T08 前完成）  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/filter_safety.py`（新建）
2. `代码/Multimodal_RAG/tests/test_filter_safety.py`（新建）

**实施内容：**
- 实现 `FilterValidationError`、`validate_user_id`、`build_user_eq_filter`（仅校验通过后生成 `user == "<id>"`）。
- 规则：strip 后 1..64，字符集 `[A-Za-z0-9_.-]`；空/空白/超长/非法字符 → 硬失败。
- 单测：合法 id；空/空白；超长；含引号/` or `/空格/emoji 等注入串；错误文案无「他户正文」sentinel。

**完成标准：**
- `tests/test_filter_safety.py` 全部通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_filter_safety.py -q
```

**禁止扩展范围：**
- 禁止修改 `graph/tools.py`（留给 T08）。
- 禁止改知识库主检索。

---

## Task T08 — search_context 强制安全过滤

**任务名称：** 上下文检索去掉手写拼接并禁止空 expr  

**计划依据：** Plan D8、D9、D14、§5、§6.2、§7.2；Spec AC-F1–F4、E-3、E-4  

**依赖任务：** T07  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/tools.py`
2. `代码/Multimodal_RAG/tests/test_search_context_filter.py`（新建）

**实施内容：**
- 删除 `f'user == "{user_name}"'` 及 `filter_expr = ''` 在缺 user 时的全库路径。
- 调用 `validate_user_id` + `build_user_eq_filter`；非法则抛 `FilterValidationError`，**不**调用 hybrid_search。
- 查询异常时返回/抛出「上下文检索失败」类结果，**禁止**去掉过滤重试。
- 单测（mock Milvus/下游）：合法 user 时 expr 正确；非法/空 user 不调用 search；模拟查询失败不出现二次无过滤调用。

**完成标准：**
- `tools.py` 无手写 user 拼接；单测通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_search_context_filter.py -q && rg -n "user ==" graph/tools.py || true
```

**禁止扩展范围：**
- 禁止改 dense/sparse 检索参数与 limit/top_k。
- 禁止改 `db_retriever` 主检索语义。

---

## Task T09 — search_node 捕获过滤失败不降级

**任务名称：** 检索节点对 FilterValidationError 安全提示且不降级全库  

**计划依据：** Plan D9、§5、§7.2；Spec AC-F3、E-3  

**依赖任务：** T08  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/search_node.py`

**实施内容：**
- 调用 `search_context` 时继续传入 user。
- 捕获 `FilterValidationError`，写入状态/日志的安全文案；不得改为无 user 再搜一次。

**完成标准：**
- 存在对 `FilterValidationError` 的处理或等价上抛且无「清空 user 重试」。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && rg -n "FilterValidationError|search_context|user" graph/search_node.py
```

**禁止扩展范围：**
- 禁止改节点图结构、其它工具调用策略、top_k。

---

## Task T10 — F5 知识库主检索无 user 过滤单测

**任务名称：** 锁定知识库检索不强制用户过滤  

**计划依据：** Plan D10、D23、§6.2 AC-F5；Spec AC-F5、BR-6  

**依赖任务：** 无（建议 T08 后执行以免误改 retriever）  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_retriever_no_user_filter.py`（新建）
2. `代码/Multimodal_RAG/milvus_db/db_retriever.py`（**仅当**发现用户侧拼接 user 过滤时做最小删除/注释；默认可不改逻辑，若本任务验证已满足则 **只改测试文件**——若只改 1 个文件亦符合 ≤3）

**实施内容：**
- 用 mock 断言主检索 `search`/`hybrid_search` 的 `expr` 不为 `user == ...`（或为既有非用户条件/None）。
- 若源码已满足，测试即可；**不要**主动给知识库加上 user 过滤。

**完成标准：**
- F5 单测通过；知识库检索行为未被加上强制 user 过滤。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_retriever_no_user_filter.py -q
```

**禁止扩展范围：**
- 禁止「顺手」为知识库增加用户隔离。
- 禁止改 collection schema。

---

## Task T11 — C2 组合防护单测

**任务名称：** 同会话路径越界与恶意 user 均被挡住  

**计划依据：** Plan §6.3 AC-C2、D16、D23；Spec AC-C2  

**依赖任务：** T02、T07（建议 T03、T08 完成后）  

**允许修改的文件：**
1. `代码/Multimodal_RAG/tests/test_sec_jail_filter_combo.py`（新建）

**实施内容：**
- 同一测试函数（或同一模块会话）内：调用 `assert_readable_path` 越界路径 → `PathJailError`；调用 `validate_user_id`/`build_user_eq_filter` 恶意 user → `FilterValidationError`。
- 断言两类错误都发生，且互不吞掉对方。

**完成标准：**
- 组合单测通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_sec_jail_filter_combo.py -q
```

**禁止扩展范围：**
- 禁止借机改生产代码（本任务仅测试，除非发现导入路径错误且须 ≤1 行修复——若需改生产文件，拆到对应 Task 重做，本任务仍只许测试文件）。

---

## Task T12 — Hygiene 禁止业务手写 user 拼接

**任务名称：** 静态检查禁止业务文件手写 user 过滤拼接  

**计划依据：** Plan D24、§8；Spec AC-F2、BR-4  

**依赖任务：** T08  

**允许修改的文件：**
1. `代码/Multimodal_RAG/scripts/check_config_hygiene.py`（扩展既有脚本；若确需独立脚本则本任务只新建 `scripts/check_filter_hygiene.py`，二选一且仅 1 个脚本文件）
2. `代码/Multimodal_RAG/tests/test_filter_hygiene.py`（新建，调用脚本或复用规则断言）

**实施内容：**
- 规则：除 `utils/filter_safety.py` 外，业务 `.py` 不得出现 `f'user == "` / `f"user ==` 字面拼接。
- Validate 可跑；当前仓库在 T08 后应通过。

**完成标准：**
- 检查以退出码 0 通过；故意在临时副本以外的正式树中无违规。
- 测试或脚本可重复执行。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python scripts/check_config_hygiene.py && python -m pytest tests/test_filter_hygiene.py -q
```
（若独立脚本则把命令中的脚本名换成 `check_filter_hygiene.py`。）

**禁止扩展范围：**
- 禁止扩大 hygiene 到无关风格检查（行宽、import 排序等）。
- 禁止删除 `filter_safety.py` 内合法插值。

---

## Task T13 — CONFIG 与 .env.example 增量文档

**任务名称：** 文档化允许根、上传目录与用户标识规则  

**计划依据：** Plan D15、§4、§8；Spec US-4  

**依赖任务：** T01（字段名以 Settings 为准）  

**允许修改的文件：**
1. `docs/CONFIG.md`
2. `代码/Multimodal_RAG/.env.example`

**实施内容：**
- 增补 `RAG_ALLOWED_READ_ROOTS`（`os.pathsep`）、`RAG_UPLOAD_DIR`、用户标识 1..64 与字符集、Jail/Filter 错误含义、B-6 一句（知识库 filename 过滤本迭代不改）。
- `.env.example` 增加对应占位行（可空注释说明）。

**完成标准：**
- 文档与 example 含上述变量与规则；无真实密钥。

**验证命令：**
```bash
rg -n "RAG_ALLOWED_READ_ROOTS|RAG_UPLOAD_DIR|用户标识" "docs/CONFIG.md" "代码/Multimodal_RAG/.env.example"
```

**禁止扩展范围：**
- 禁止重写整份 CONFIG 为无关主题。
- 禁止加入 Langfuse/意图等 OoS 配置冒充本能力。

---

## 总览与依赖图

```
T01 ─┬─► T02 ─┬─► T03 ─┬─► T04
     │        │        └─► T05
     │        └─► T06
     └─► T13

T07 ──► T08 ─┬─► T09
             └─► T12

T02 + T07 ──► T11
T08 之后建议 ──► T10
```

| Task | 主要 AC / 决策 | ≤3 文件 |
|------|----------------|---------|
| T01 | D2/D4/D18、J4 根配置 | 2 |
| T02 | AC-J1–J5、B-3/B-7、E-5 | 2 |
| T03 | AC-C1 读图点、D25 | 2 |
| T04 | AC-C1 workflow | 1 |
| T05 | D4 Gradio | 1 |
| T06 | D11 db_operator | 1 |
| T07 | AC-F2–F4 核心 | 2 |
| T08 | AC-F1–F4、E-4 | 2 |
| T09 | AC-F3、E-3 | 1 |
| T10 | AC-F5 | 1–2 |
| T11 | AC-C2 | 1 |
| T12 | D24 | 2 |
| T13 | D15 | 2 |

**全部 Task 完成后建议回归：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_path_jail.py tests/test_image_to_base64_jail.py tests/test_filter_safety.py tests/test_search_context_filter.py tests/test_retriever_no_user_filter.py tests/test_sec_jail_filter_combo.py tests/test_filter_hygiene.py tests/test_settings_allowed_roots.py -q && python scripts/check_config_hygiene.py
```

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-03-13 | 首版：自 Plan v1.1.0 拆 T01–T13 |

---

**下一步（SDD）：** 按序 Implement T01→T13；失败按 Plan/宪法回退规则处理。
