# Plan：路径 Jail + 向量库过滤条件参数化（安全）

| 项 | 内容 |
|----|------|
| 计划 ID | PLAN-SEC-JAIL-FILTER-001 |
| 版本 | **1.1.0** |
| 状态 | **Locked**（设计决策已拍板，可拆 Tasks） |
| 日期 | 2026-03-13 |
| 对应 Spec | `docs/spec-path-jail-milvus-filter.md` **v1.1.0**（SPEC-SEC-JAIL-FILTER-001，Clarified） |
| 宪法引用 | `docs/constitution.md` §5.2、§5.3 |
| 前置依赖 | SPEC-CFG-EXT-001 / PLAN-CFG-EXT-001 已落地（Settings、`RAG_*`、Milvus 工厂） |
| SDD 约束 | **不修改** Spec 功能范围与验收标准；仅给出实现方案；**不覆盖** `docs/plan.md`（配置外置） |
| 修订说明 | 相对 v1.0.0：关闭分隔符/模块落点/验证方式/hygiene 分叉；对齐 B-7 相对根语义、E-5 权限类、D13 错误码 |

---

## 0. 已拍板决策清单（Locked Decisions）

| ID | 决策 | 来源 |
|----|------|------|
| D1 | 用户过滤非法 / 空 / 超长 / 非法字符：**硬失败**（抛 `FilterValidationError`），不返回命中列表，**禁止**无过滤重试 | Clarify Q1 |
| D2 | 允许根 = 已配置且非空的 `resolve(RAG_OUTPUT_DIR)` ∪ `resolve(RAG_IMAGES_DIR)` ∪ `parse(RAG_ALLOWED_READ_ROOTS)`；未配置的项跳过；**全部跳过后根集合为空 ⇒ 禁止按路径读盘** | Clarify Q2 |
| D3 | 用户标识：`strip` 后长度 **1..64**；字符集仅 **`[A-Za-z0-9_.-]`**；空白/超长/非法字符一律拒绝 | Clarify Q3 |
| D4 | Gradio / 上传：落盘目录 = **`RAG_UPLOAD_DIR`（已配置）否则 `RAG_IMAGES_DIR`**；落盘后再经 jail 读取；**禁止**对系统全局 temp 任意路径放行 | Clarify Q4 |
| D5 | 路径判定用 **`Path.resolve()` 后的真实路径**；符号链接最终目标必须落在某一允许根内（`is_relative_to`） | Clarify Q5 |
| D6 | 新建 **`utils/path_jail.py`**：`get_allowed_read_roots()`、`assert_readable_path(path) -> Path`；异常类名 **`PathJailError`**，带 **`code`** 字段 | 架构 |
| D7 | 新建 **`utils/filter_safety.py`**：`validate_user_id()`、`build_user_eq_filter(user_id) -> str`；异常类名 **`FilterValidationError`**；对外文案经统一安全提示，**不回显**其它用户正文 | 架构 |
| D8 | `build_user_eq_filter`：**仅**对已通过 `validate_user_id` 的标识生成过滤表达式；业务代码**禁止**手写 `f'user == "{...}"'` | 防注入 |
| D9 | `graph/tools.py` 的 `search_context`：**始终要求**合法 `user_name`；缺省/非法 → D1，**不得**再走 `filter_expr=''` | AC-F2/F3 |
| D10 | 知识库主检索（`milvus_db/db_retriever.py`）**保持**不强制用户过滤（AC-F5）；本迭代不改 filename 过滤；日后用户侧过滤必须走 `filter_safety` | BR-6 |
| D11 | 所有按路径字符串读本地文件前必须 `assert_readable_path`；挂钩点固定为：`utils/embeddings_utils.py` 的 `image_to_base64`、`graph/workflow.py`、`graph/workflow_gradio.py`、`milvus_db/db_operator.py`（读 `image_path` 时） | AC-J* / AC-C1 |
| D12 | `assert_readable_path` 成功当且仅当目标为**存在的常规文件**且落在根内；目录 → `code=not_a_file` | B-2 |
| D13 | 解析后路径在某一根内、但文件不存在 → `PathJailError(code=not_found)`；**不得**改读根外。对外用户文案可与越界共用「路径不允许或无法读取」；**单测用 `code` 区分** | B-1 |
| D14 | 向量库在已构造安全过滤后查询失败：对用户呈现「上下文检索失败」；**禁止**去掉过滤重试 | E-4 |
| D15 | `docs/CONFIG.md` + `.env.example` 增补 `RAG_ALLOWED_READ_ROOTS`、`RAG_UPLOAD_DIR`、用户标识规则、Jail/Filter 错误说明 | 运维 |
| D16 | Validate：**单测必过**覆盖全部 AC-J/F/C；**不做**依赖真实敏感文件正文的集成冒烟 | DoD |
| D17 | 不引入 OS 级沙箱、不改 top_k/评估/路由；不重做配置外置 | OoS |
| D18 | `RAG_ALLOWED_READ_ROOTS` 分隔符**仅**使用 **`os.pathsep`**（Windows `;`，POSIX `:`） | 关分叉 |
| D19 | 相对路径语义（B-7）：若输入为相对路径，则对每个允许根计算 `(root / rel).resolve()`，取**第一个**仍落在该 root 内且为常规文件的候选；若无候选 → `code=outside_root` 或 `not_found`（按是否曾落在根内但缺文件）。**禁止**仅按进程 cwd 解释相对路径后直接放行 | 对齐 Spec B-7 |
| D20 | 绝对路径：`Path(input).expanduser().resolve()`，再 `is_relative_to` 各 root | D5 |
| D21 | `PermissionError` → `PathJailError(code=permission)`（满足 Spec E-5「权限类」）；对外用户文案仍为「路径不允许或无法读取」，**不**泄露路径探测细节 | E-5 |
| D22 | `PathJailError.code` 枚举固定为：`roots_empty` \| `outside_root` \| `not_a_file` \| `not_found` \| `permission` | D6/D12/D13/D21 |
| D23 | AC 验证方式锁定：J1–J5、F1–F4、C1、C2、B-3 → **单元测试必过**；F5 → **单元测试**断言 `db_retriever` 检索调用 **无** user 过滤 expr（mock）；**不**用「仅代码审查」替代 | 关分叉 |
| D24 | Hygiene：**必做**——扩展或新建检查：业务 `.py`（除 `filter_safety.py`）禁止出现 `f'user == "` / `f"user ==` 字面拼接；Validate 必跑 | 关分叉 |
| D25 | 读盘挂钩实现落点：**在 `utils/embeddings_utils.image_to_base64` 入口调用 `assert_readable_path`**（该函数为唯一集中读图编码点）；workflow / db_operator 凡直接 `open`/PIL 读路径处同样先 jail，不得绕过 `image_to_base64` 又不 jail | D11 |

---

## 1. 目标与非目标

### 1.1 目标

1. 不可信本地读路径 → 仅允许根内真实路径可读。  
2. 按用户过滤的上下文检索 → 校验后的过滤；非法则硬失败，绝不静默全库。  
3. 安全提示可区分路径类 vs 过滤类，且不泄文件正文/他人数据。

### 1.2 非目标

与 Spec §8 一致：出站代理、密钥外置重做、Langfuse、意图、GraphRAG、容器沙箱、账号体系产品化、检索算法变更。

---

## 2. 技术选型（全部已锁定）

| 决策 | 选型（终稿） | 理由 |
|------|----------------|------|
| 路径规范化 | `pathlib.Path.resolve()` + `is_relative_to(root)` | D5 |
| 相对路径 | 按 D19 对每个允许根拼接后再 resolve | D19 / B-7 |
| 允许根来源 | `RAG_OUTPUT_DIR` + `RAG_IMAGES_DIR` + `RAG_ALLOWED_READ_ROOTS`（**仅** `os.pathsep`） | D2 / D18 |
| 上传落盘 | `RAG_UPLOAD_DIR` 若配置否则 `RAG_IMAGES_DIR`，再 jail | D4 |
| 用户校验 | 正则 `^[A-Za-z0-9_.-]{1,64}$`（strip 后） | D3 |
| 过滤构造 | `build_user_eq_filter` 唯一出口 | D8 |
| 上下文检索 | `search_context` 强制合法 user | D9 |
| 知识库检索 | 不加 user 过滤 | D10 |
| 读图集中点 | `embeddings_utils.image_to_base64` 内 jail | D25 |
| 异常 | `PathJailError(code=...)` / `FilterValidationError` | D6/D7/D22 |
| Hygiene | 禁止业务手写 user 拼接；Validate 必跑 | D24 |

**明确不引入：** 额外沙箱进程、第二套 Settings、ORM、改写 Milvus schema、cwd-only 相对路径放行。

---

## 3. 架构

### 3.1 逻辑结构

```
Settings (RAG_OUTPUT/IMAGES + RAG_ALLOWED_READ_ROOTS + RAG_UPLOAD_DIR)
        │
        ├─► path_jail.get_allowed_read_roots()
        │         └─► assert_readable_path(user_path) ──成功──► image_to_base64 / 读文件
        │                              └──失败──► PathJailError(code=…)（无正文）
        │
        └─► filter_safety.validate_user_id / build_user_eq_filter
                  └─► search_context(expr=…) ──成功──► 仅该用户命中
                                   └──失败──► FilterValidationError（不全库）
```

### 3.2 `assert_readable_path` 算法（终稿）

```
roots = get_allowed_read_roots()   # 各根已 resolve
if not roots:
    raise PathJailError(code="roots_empty", ...)

raw = Path(input).expanduser()

def under_any_root(resolved: Path) -> Path | None:
    for r in roots:
        if resolved == r or resolved.is_relative_to(r):
            return r
    return None

candidates: list[Path] = []
if raw.is_absolute():
    candidates = [raw.resolve()]
else:
    # D19：相对允许根，不是相对 cwd 放行
    for r in roots:
        candidates.append((r / raw).resolve())

last_in_root_missing = False
for resolved in candidates:
    root = under_any_root(resolved)
    if root is None:
        continue
    try:
        if not resolved.exists():
            last_in_root_missing = True
            continue
        if not resolved.is_file():
            raise PathJailError(code="not_a_file", ...)
        # 再 resolve 一次确保符号链接最终目标仍在根内（D5）
        final = resolved.resolve()
        if under_any_root(final) is None:
            raise PathJailError(code="outside_root", ...)
        return final
    except PermissionError as e:
        raise PathJailError(code="permission", ...) from e

if last_in_root_missing:
    raise PathJailError(code="not_found", ...)
raise PathJailError(code="outside_root", ...)
```

日志可记规范化路径与 `code`；**禁止**记文件正文。

对外用户文案（CLI/Gradio）：统一「路径不允许或无法读取」（E-1/E-2/E-5 用户侧可同文案；E-2 在 `roots_empty` 时可用「允许读路径根未配置」以利运维）。

### 3.3 `validate_user_id` / `build_user_eq_filter`（终稿）

```
if user is None or strip 后为空: raise FilterValidationError("用户标识无效")
if len > 64: raise FilterValidationError("用户标识无效")
if not regex match: raise FilterValidationError("用户标识无效")
return f'user == "{user}"'   # 仅此时允许插值
```

`search_context`：**先** validate + build，**再** hybrid_search；捕获查询异常后不得 `expr=""` 重试。

### 3.4 错误模型

| 类型 | code / 条件 | 对外消息 | 禁止 |
|------|-------------|----------|------|
| `PathJailError` | `roots_empty` | 「允许读路径根未配置」 | 文件正文 |
| `PathJailError` | `outside_root` / `not_a_file` / `not_found` / `permission` | 「路径不允许或无法读取」 | 正文、根外探测细节 |
| `FilterValidationError` | — | 「过滤条件非法或用户标识无效」 | 其它用户 context 正文 |
| 查询失败（已带安全过滤） | — | 「上下文检索失败」 | 去掉过滤重试 |

---

## 4. 配置项契约（增量）

| 环境变量 | 必填规则 | 说明 |
|----------|----------|------|
| `RAG_OUTPUT_DIR` | 沿用 cfg-ext；非空则进入允许根 | D2 |
| `RAG_IMAGES_DIR` | 同上 | D2 |
| `RAG_ALLOWED_READ_ROOTS` | 可空；非空时按 **`os.pathsep`** 拆分 | D18 |
| `RAG_UPLOAD_DIR` | 可空；空则上传落盘用 `RAG_IMAGES_DIR` | D4 |

`get_allowed_read_roots()`：对每一非空项 `resolve`；去重；保持稳定顺序（OUTPUT → IMAGES → 附加根）。

---

## 5. 模块改造清单（落点唯一）

| 模块 | 改造（终稿） | 覆盖 AC |
|------|--------------|---------|
| **新建** `utils/path_jail.py` | roots + assert_readable_path + PathJailError(code) | J1–J5, C1, B/E |
| **新建** `utils/filter_safety.py` | validate + build_user_eq_filter + FilterValidationError | F1–F4, C2 |
| `utils/settings.py` | `rag_allowed_read_roots`、`rag_upload_dir`；按 `os.pathsep` 解析 | J4, D2, D18 |
| `utils/embeddings_utils.py` | `image_to_base64` 入口 `assert_readable_path` | J1–J3, C1, D25 |
| `graph/workflow.py` | 读图路径经 jail；捕获 PathJailError | J*, C1 |
| `graph/workflow_gradio.py` | 上传落入 D4 目录后再读；jail；安全提示 | J*, C1, D4 |
| `graph/tools.py` | 删除手写拼接；强制 validate + build；禁止空 expr | F1–F4 |
| `graph/search_node.py` | 传递 user；捕获 FilterValidationError 不降级 | F3, E-3 |
| `milvus_db/db_operator.py` | 读 `image_path` 前 jail | J*, C1 |
| `milvus_db/db_retriever.py` | 不加 user 过滤（确认） | F5 |
| `docs/CONFIG.md` + `.env.example` | 增量 | D15 |
| `scripts/check_config_hygiene.py`（或专用检查脚本） | D24 规则；Validate 必跑 | D24 |
| **新建** `tests/test_path_jail.py` | J*、B-3、B-7、E-5 code | D23 |
| **新建** `tests/test_filter_safety.py` | F1–F4、C2 | D23 |
| **新建或扩展** `tests/test_retriever_no_user_filter.py` | F5 mock 无 user expr | D23 |

---

## 6. 逐条验收标准覆盖

### 6.1 路径 Jail

| Spec | 设计（终稿） | 验证（锁定） |
|------|--------------|--------------|
| **AC-J1** | 根内合法文件经 assert 返回 final；`image_to_base64` 可继续 | **单测**必过 |
| **AC-J2** | `..` 逃逸 resolve 后出根 → `outside_root`；断言未 `open` | **单测**必过 |
| **AC-J3** | 根外绝对路径 → `outside_root` | **单测**必过 |
| **AC-J4** | 空根 → `roots_empty` | **单测**必过 |
| **AC-J5** | 错误串/日志无文件正文 sentinel | **单测**必过 |

### 6.2 向量库过滤

| Spec | 设计（终稿） | 验证（锁定） |
|------|--------------|--------------|
| **AC-F1** | 合法 U → `expr=user == "U"`；mock 断言调用参数 | **单测**必过 |
| **AC-F2** | 注入串 validate 失败 → 不调用 search | **单测**必过 |
| **AC-F3** | `None`/`""`/空白 → FilterValidationError；无空 expr | **单测**必过 |
| **AC-F4** | 过滤类文案；无他户正文 sentinel | **单测**必过 |
| **AC-F5** | `db_retriever` 检索无 user expr | **单测** mock 必过 |

### 6.3 综合

| Spec | 设计（终稿） | 验证（锁定） |
|------|--------------|--------------|
| **AC-C1** | 问答读图经 jail；越界无 base64 成功 | **单测**必过（可 mock 下游） |
| **AC-C2** | 同会话先后越界路径 + 恶意 user → 两类错误均出现 | **单测**必过 |

### 6.4 边界与异常挂钩

| Spec | 挂钩（终稿） |
|------|----------------|
| B-1 | `code=not_found`；不改读根外 |
| B-2 | `code=not_a_file` |
| B-3 | symlink 最终目标出根 → `outside_root`；**单测必有** |
| B-4 | 空白 user → F3 |
| B-5 | len>64 → FilterValidationError |
| B-6 | 本迭代不改知识库 filename 过滤；CONFIG 一句声明 |
| B-7 | **D19** 相对允许根；单测：相对合法/非法 |
| E-1 | `outside_root` |
| E-2 | `roots_empty` |
| E-3 | FilterValidationError（D1） |
| E-4 | 禁止无过滤重试 |
| E-5 | `code=permission` |

---

## 7. 时序

### 7.1 问答读图

```
用户路径 / Gradio 上传
  →（Gradio）保存到 RAG_UPLOAD_DIR（若配置）否则 RAG_IMAGES_DIR
  → assert_readable_path（D19/D20）
       失败 → PathJailError → 安全文案，不调用多模态
       成功 → image_to_base64(resolved) → 既有多模态节点
```

### 7.2 按用户上下文检索

```
search_node 传入 user
  → validate_user_id
       失败 → FilterValidationError → 安全文案，不 search
  → build_user_eq_filter
  → hybrid_search(..., expr=filter)
       失败 → 「上下文检索失败」，禁止 expr="" 重试
```

---

## 8. 测试与 DoD

| 层级 | 要求 |
|------|------|
| 单元 | `test_path_jail.py`：J1–J5、B-2/B-3/B-7、E-5；`test_filter_safety.py`：F1–F4、C2；F5 mock 单测 |
| 回归 | 不改 top_k；知识库无强制 user |
| 文档 | CONFIG + `.env.example` 增量 |
| 静态 | **D24 hygiene 必过** |

**合并 DoD：** 上表单测 ✅ + hygiene ✅ + CONFIG/example 已更新 + `tools.py` 无手写 user 拼接 + §11 追溯全部勾选。

---

## 9. 实施分期（供 Tasks）

| 阶段 | 内容 | 退出 |
|------|------|------|
| P1 | `path_jail` + Settings 根字段（`os.pathsep`）+ 单测 J*/B-3/B-7 | AC-J* |
| P2 | `embeddings_utils.image_to_base64` + workflow(s) + `db_operator` 挂钩 | AC-C1 |
| P3 | `filter_safety` + `tools.search_context` + 单测 F1–F4 | AC-F1–F4 |
| P4 | Gradio 落盘 D4 + F5 单测 + C2 + hygiene D24 + CONFIG/example | AC-C2、F5、D15、D24 |

Tasks 遵守宪法：单任务 ≤3 文件。

---

## 10. 风险与缓解（已选方案，无「或」）

| 风险 | 缓解（唯一） |
|------|----------------|
| Milvus 无真正参数绑定 | 白名单校验 + 唯一 build 函数；禁止其它拼接 |
| Gradio temp 在根外 | D4 强制落入 upload/images |
| 符号链接逃逸 | D5 resolve 最终路径 |
| 空 user 历史行为=全库 | D9 强制校验 |
| jail 误杀合法图片 | D2 默认含 OUTPUT/IMAGES；附加根文档化 |
| 相对路径歧义 | D19 相对允许根，禁止 cwd-only 放行 |

---

## 11. Spec 验收追溯总表

| Spec ID | Plan 节 | 设计摘要 | 验证 |
|---------|---------|----------|------|
| AC-J1 | §6.1 | 根内可读 | 单测 |
| AC-J2 | §6.1 | `..` 拒绝 | 单测 |
| AC-J3 | §6.1 | 根外绝对路径拒绝 | 单测 |
| AC-J4 | §6.1 | 空根拒绝 | 单测 |
| AC-J5 | §6.1 | 无正文泄露 | 单测 |
| AC-F1 | §6.2 | 合法 user + expr | 单测 |
| AC-F2 | §6.2 | 注入不 search | 单测 |
| AC-F3 | §6.2 | 空标识硬失败 | 单测 |
| AC-F4 | §6.2 | 过滤文案安全 | 单测 |
| AC-F5 | §6.2 | 知识库无 user expr | 单测 |
| AC-C1 | §6.3 | 问答读图经 jail | 单测 |
| AC-C2 | §6.3 | 两类防护同时有效 | 单测 |
| B-1…B-7 | §6.4 | 含 D19/B-7 | 单测 |
| E-1…E-5 | §6.4 | 含 permission code | 单测 |

**覆盖计数：** Spec 验收 ID **12/12**；B/E 全挂钩。

---

## 12. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-03-13 | Clarified Q1–Q5 锁定；逐条覆盖 AC |
| 1.1.0 | 2026-03-13 | 关闭分叉：D18–D25；B-7/E-5/D13 对齐；验证与 hygiene 必做 |

---

## 13. v1.1.0 三项自检

| # | 检查项 | 结果 |
|---|--------|------|
| 1 | Spec 每条 AC 在 Plan 有对应设计 | **通过**（§6 + §11，12/12） |
| 2 | 无待定/可选方案分叉 | **通过**（验证方式、hygiene、分隔符、模块落点均已唯一锁定） |
| 3 | 决策无矛盾 | **通过**（B-7=D19；E-5=`code=permission`；D13=`code=not_found` 与对外同文案） |

---

**下一步（SDD）：** 拆 Tasks（单任务 ≤3 文件）→ Implement。
