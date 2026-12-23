# Plan：密钥、向量库连接与路径全部配置外置

| 项 | 内容 |
|----|------|
| 计划 ID | PLAN-CFG-EXT-001 |
| 版本 | **1.1.0** |
| 状态 | **Locked**（设计决策已拍板，可拆 Tasks） |
| 日期 | 2026-03-13 |
| 对应 Spec | `docs/spec.md` **v1.1.0**（SPEC-CFG-EXT-001，Clarified） |
| 宪法引用 | `docs/constitution.md` §2.5、§5.1、§6.2、§8 |
| SDD 约束 | **不修改** Spec 功能范围与验收标准；仅给出实现方案 |
| 修订说明 | 相对 v1.0.0：关闭全部「或 / 可选方案」分叉，消除判定双轨与 import 时机矛盾 |

---

## 0. 已拍板决策清单（Locked Decisions）

下列决策为终稿，Implement / Tasks **不得**再另选替代方案：

| ID | 决策 |
|----|------|
| D1 | 配置模型：**Pydantic Settings**（依赖 `pydantic-settings` 写入 `requirements.txt`） |
| D2 | 新建 `代码/Multimodal_RAG/utils/settings.py` 为配置唯一真相源；`env_utils.py` 仅保留薄兼容再导出（或逐步改为从 Settings 取值），业务新代码禁止直接 `os.getenv` |
| D3 | 运维文档固定为 **`docs/CONFIG.md`**；模板固定为 **`代码/Multimodal_RAG/.env.example`** |
| D4 | `PROJECT_ROOT` = `代码/Multimodal_RAG` 目录；相对路径一律相对该根解析 |
| D5 | 异常类名固定：`ConfigMissingError`、`ConfigInvalidError`；另用 `safe_error_message()` 包装下游异常 |
| D6 | 「当前启用」**只认环境开关**，不根据「代码是否实际调用」动态放宽/收紧必填 |
| D7 | `ENABLE_MULTIMODAL=false` 时：禁止走多模态 LLM / 多模态嵌入客户端；问答与建库入口不得调用这些客户端 |
| D8 | `my_llm`：**惰性工厂**（`get_llm()` / `get_multimodal_llm()` / `get_embedding()` / `get_zhipu_client()`）；**禁止**模块 import 时副作用构造客户端 |
| D9 | 当 `LLM_PROVIDER=openai`（默认）时：`OPENAI_API_KEY` 与 **`OPENAI_BASE_URL` 均为必填** |
| D10 | 当 `ENABLE_MULTIMODAL=true`（默认）时：`ALIBABA_API_KEY` 与 **`ALIBABA_BASE_URL` 均为必填** |
| D11 | `splitter` / `common_utils` / `main` 主路径与 `__main__` 演示：**只读 Settings**；不保留第二套「相对默认主路径」绕过配置 |
| D12 | AC-C1：固定交付 `代码/Multimodal_RAG/scripts/smoke_config.py`（远端可 mock）+ `docs/CONFIG.md` 附录人工确认清单 |
| D13 | AC-C3：Validate **必须**执行 `scripts/check_config_hygiene.py`；有 CI 则接入，无 CI 则合并前本地必跑（写入 DoD） |
| D14 | Milvus：`get_milvus_client()` 惰性单例；无 URI/USER/PASSWORD 时失败；**无任何源码字面量回退** |
| D15 | 配置加载：进程启动 `load_dotenv(override=True)` + 构建 Settings；**不支持热更新**；改 env 须重启 |
| D16 | Hygiene 脚本路径固定：`代码/Multimodal_RAG/scripts/check_config_hygiene.py` |
| D17 | `.env` 必须被 gitignore；真实密钥永不入库 |

---

## 1. 目标与非目标

### 1.1 目标

将密钥、Milvus 连接、业务路径从源码字面量迁出到**进程启动时加载的外部配置**，并在缺失/无效时按 Spec 阻断对应能力、不泄露机密。

### 1.2 非目标（与 Spec §8 一致）

路径 jail、Milvus filter 参数化、Langfuse、热更新、配置 UI、多租户、Graph/Neo4j 连接外置、业务规则变更。

---

## 2. 技术选型（全部已锁定）

| 决策 | 选型（终稿） | 理由 |
|------|----------------|------|
| 配置投递 | 环境变量；可用 `.env`（`python-dotenv`）补充，非必须有文件 | 宪法 §2.5；纯 env 部署同样合法 |
| 配置模型 | **Pydantic Settings**（D1） | 校验、strip、类型 |
| 模块落点 | **`utils/settings.py`**（D2） | 单一真相源 |
| 密钥存储 | `.env` 不入库；仅 `.env.example`（D3/D17） | AC-K4 / BR-6 |
| Milvus 客户端 | `get_milvus_client()` 惰性单例（D14） | AC-M3 |
| 路径 | `pathlib.Path` + `PROJECT_ROOT`（D4） | AC-P4 |
| 能力开关 | 仅 env 开关（D6/D7） | BR-7 |
| 热更新 | 不做（D15） | BR-8 / E-6 |
| `MILVUS_DB_NAME` | 可选；空则不传给客户端 | BR-10（Spec 产品可选，非技术分叉） |
| 仓内门禁 | `check_config_hygiene.py` 必跑（D13/D16） | AC-C3 |
| LLM 客户端 | 惰性工厂（D8） | AC-K2 时机 |

**明确不引入：** Redis、Vault、配置中心、配置 UI、第二套 Settings 实现。

---

## 3. 架构

### 3.1 逻辑结构

```
[.env / 环境变量]
        │ 进程启动 load_dotenv + Settings()
        ▼
┌─────────────────── utils/settings.py ───────────────────┐
│  Settings + require_llm_keys / require_embedding_keys     │
│  require_search_keys / require_milvus / require_paths      │
│  ConfigMissingError / ConfigInvalidError / safe_error_*   │
└─────────────┬─────────────────┬──────────────────────────┘
              ▼                 ▼                 ▼
        my_llm 工厂      get_milvus_client()   main / splitter
        embeddings       collections_operator  只读 path 字段
        tools(search)
```

无独立 `PathProvider` 类：路径即 Settings 字段。

### 3.2 加载与校验时序（D15）

```
进程启动
  → load_dotenv(override=True)（若存在 .env）
  → 构建 Settings（全字符串 strip；空串=未配置）
  → 不做「全能力一次校验」
  → 进入入口时按需 require：
       建库（main）:
         require_paths
         require_embedding_keys   # 因默认 ENABLE_MULTIMODAL=true 且入库需嵌入
         require_milvus
       问答（workflow / workflow_gradio）:
         require_llm_keys
         if ENABLE_MULTIMODAL: require_embedding_keys
         require_milvus
         if ENABLE_WEB_SEARCH: require_search_keys
  → 变更配置：重启进程后重新加载（文档写明）
```

### 3.3 错误模型（D5）

| 类型 | 用途 | 对外消息 |
|------|------|----------|
| `ConfigMissingError` | 必填缺失/空 | 类别 + 环境变量名；**不打印值** |
| `ConfigInvalidError` | 格式非法 | 同上 |
| 经 `safe_error_message` 包装的下游错误 | 认证失败/不可达 | 固定文案如「向量库连接或认证失败」「上游认证失败」；过滤含 `api_key`/`password`/`Authorization` 的片段 |

Gradio status / CLI / 面向用户的 log：只输出安全文案。允许 debug 记录「某变量是否已设置」布尔值。

---

## 4. 配置项契约

### 4.1 环境变量表

| 环境变量 | 类别 | 必填规则（终稿） |
|----------|------|------------------|
| `LLM_PROVIDER` | 开关 | 可选；**默认 `openai`** |
| `OPENAI_API_KEY` | 密钥 | `LLM_PROVIDER=openai` 时必填 |
| `OPENAI_BASE_URL` | 入口 | `LLM_PROVIDER=openai` 时**必填**（D9） |
| `ENABLE_MULTIMODAL` | 开关 | 可选；**默认 `true`**（解析为布尔） |
| `ALIBABA_API_KEY` | 密钥 | `ENABLE_MULTIMODAL=true` 时必填 |
| `ALIBABA_BASE_URL` | 入口 | `ENABLE_MULTIMODAL=true` 时**必填**（D10） |
| `ENABLE_WEB_SEARCH` | 开关 | 可选；**默认 `false`** |
| `ZHIPU_API_KEY` | 密钥 | **仅** `ENABLE_WEB_SEARCH=true` 时必填 |
| `DEEPSEEK_API_KEY` / `K2_API_KEY` / 对应 `*_BASE_URL` | 密钥 | **仅** `LLM_PROVIDER` 取对应值时必填；未选中可不出现 |
| `MILVUS_URI` | 向量库 | 任一知识库入口必填 |
| `MILVUS_USER` | 向量库 | 同上 |
| `MILVUS_PASSWORD` | 向量库 | 同上 |
| `MILVUS_DB_NAME` | 向量库 | **可选**；空=不使用（文档声明） |
| `RAG_OUTPUT_DIR` | 路径 | 建库入口必填 |
| `RAG_IMAGES_DIR` | 路径 | 建库入口必填 |

布尔解析约定：`true`/`1`/`yes`（大小写不敏感）为真；其余为假；未设置用默认值。

### 4.2 能力 → 必填（只认开关，D6）

| 能力 | 开关 | 必填项 |
|------|------|--------|
| 文本 LLM | `LLM_PROVIDER` | 该供应商 KEY + BASE_URL（openai 见 D9） |
| 多模态 LLM / 嵌入 | `ENABLE_MULTIMODAL=true` | `ALIBABA_API_KEY` + `ALIBABA_BASE_URL` |
| 联网搜索 | `ENABLE_WEB_SEARCH=true` | `ZHIPU_API_KEY` |
| 知识库 | 进入建库入库或问答检索 | `MILVUS_URI/USER/PASSWORD` |
| 建库写盘 | 进入 `main` 解析/入库 | `RAG_OUTPUT_DIR`、`RAG_IMAGES_DIR` |

`ENABLE_MULTIMODAL=false`：**代码路径必须短路**，不得调用多模态/阿里嵌入（D7）。此时建库若仍需嵌入，则建库入口应拒绝并提示「建库需要 ENABLE_MULTIMODAL=true」——**拍板：建库始终要求 `ENABLE_MULTIMODAL=true`**（入库依赖多模态/嵌入）；仅「纯本地且不碰嵌入与知识库」的工具入口可在无多模态下运行（若无此类入口则忽略）。

### 4.3 规范化与路径（B-4、AC-P4、B-2）

- 全部字符串配置：`strip()`；空 ⇒ 未配置。  
- 绝对路径：原样；相对路径：相对 `PROJECT_ROOT`（D4）。  
- 写盘前：`mkdir(parents=True, exist_ok=True)`；`PermissionError` → 路径类失败（E-3/B-3）。  
- 日志目录：维持相对 `PROJECT_ROOT/logs`，不新增必填 env（Spec Q4）。

---

## 5. 模块改造清单（落点唯一）

| 模块 | 改造（终稿） | 覆盖 |
|------|--------------|------|
| **新建** `utils/settings.py` | Settings + require_* + 异常 + safe_error_message | 全部 |
| `utils/env_utils.py` | 薄封装：从 Settings 读出旧常量名，避免大爆炸；或标记 deprecated | 兼容 |
| `milvus_db/collections_operator.py` | 删除写死连接；`get_milvus_client()`；引用方全部改为工厂 | AC-M* |
| `main.py` | Settings 路径；启动前 require_paths + require_embedding_keys + require_milvus | AC-P*、C1 |
| `splitters/splitter_md.py` | 构造参数来自调用方传入的 Settings 路径；`__main__` 亦 require 后读 Settings | AC-P5 |
| `utils/common_utils.py` | 删除绝对路径默认；删除目录函数改为显式参数（由调用方传 Settings 路径） | AC-P5 |
| `my_llm.py` | 惰性工厂；无 import 期客户端（D8） | AC-K* |
| `graph/tools.py` | 搜索前检查 `ENABLE_WEB_SEARCH`；true 则 require_search_keys；client 经工厂 | B-1 |
| `graph/workflow.py` / `workflow_gradio.py` | 入口 require_llm +（多模态时）embedding + milvus；使用工厂获取模型 | AC-K2 |
| `utils/embeddings_utils.py` | Key 来自 Settings；缺则由上层 require 保证 | AC-K1 |
| `代码/Multimodal_RAG/.gitignore` 或仓库根 gitignore | 忽略 `.env` | AC-K4 |
| **新建** `.env.example` | 占位符全表 | AC-C2 |
| **新建** `docs/CONFIG.md` | 变量表、能力对照、重启说明、db 不使用、冒烟附录 | AC-C2、C1 |
| **新建** `scripts/check_config_hygiene.py` | 扫描违规模式，失败非零退出 | AC-C3 |
| **新建** `scripts/smoke_config.py` | 三联冒烟（可 mock） | AC-C1 |
| `requirements.txt` | 增加 `pydantic-settings`（若尚未满足） | D1 |

---

## 6. 逐条验收标准覆盖

### 6.1 密钥

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-K1** | 工厂从 Settings 读 Key/BaseURL；合法 env 下调用成功 | `smoke_config.py` 含一次 LLM 或 embedding（可 mock SDK） |
| **AC-K2** | 入口 `require_*`；无源码备用 Key；惰性工厂避免空 Key 伪成功 | 单测清空 env → `ConfigMissingError` |
| **AC-K3** | 一律 `safe_error_message` | 单测含假 key 的异常串 → 输出无该串 |
| **AC-K4** | gitignore + `.env.example` 占位 + hygiene | 脚本通过 |

### 6.2 向量库

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-M1** | 工厂参数仅来自 `MILVUS_*` | 单测断言构造参数；可选真实 list_collections |
| **AC-M2** | 无硬编码；改 env **重启** 后新进程读新值 | 单测两次 Settings 快照不同 URI；手册一步写在 CONFIG 附录 |
| **AC-M3** | `require_milvus` + 禁止字面量回退 | 单测 + hygiene |
| **AC-M4** | 捕获连接/认证错误 → 固定安全文案 | 单测包装；**必须**有用 mock 抛认证错误的用例（不再标可选） |
| **AC-M5** | 删除 `39.100.*` / `password="Milvus"` | hygiene + diff |

### 6.3 路径

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-P1** | `main` 使用 Settings 两路径 | 临时目录集成或冒烟写盘 |
| **AC-P2** | 只改 env + 重启 | CONFIG 附录步骤 |
| **AC-P3** | `require_paths` | 单测 |
| **AC-P4** | `PROJECT_ROOT` 相对解析 | 单测相对→绝对；双临时根冒烟 |
| **AC-P5** | 清除生效绝对路径；hygiene 扫 `E:\\`、`/root/autodl` 等（可排除纯文档 `docs/*.md` 中的说明性示例，**不得**排除 `.py`） | 脚本 |

### 6.4 综合

| Spec | 设计（终稿） | 验证 |
|------|--------------|------|
| **AC-C1** | `smoke_config.py` + CONFIG 附录清单 | 脚本退出码 0 + 清单勾选 |
| **AC-C2** | **仅** `docs/CONFIG.md` + `.env.example` | 文档评审 |
| **AC-C3** | hygiene **Validate 必跑**（D13） | 脚本非零失败 |

### 6.5 边界与异常

| Spec | 挂钩 |
|------|------|
| B-1 | `ENABLE_WEB_SEARCH=false` 不 require Zhipu |
| B-2 | mkdir |
| B-3 | PermissionError → 路径错误 |
| B-4 | strip |
| B-5 | 不校验空 `MILVUS_DB_NAME` |
| B-6 | 校验按入口；知识库入口必 milvus |
| B-7 | 占位符非代码 fallback |
| E-1…E-5 | Config* + safe_error_message |
| E-6 | 无热更新；CONFIG 声明重启 |

---

## 7. 建库时序（终稿）

```
运维配置 .env → 启动 main.py
  → Settings 加载
  → require_paths + require_embedding_keys + require_milvus
       失败 → ConfigMissingError → 安全文案
       成功 → 解析写 RAG_OUTPUT_DIR
            → Splitter(RAG_IMAGES_DIR)
            → milvus via get_milvus_client()
```

---

## 8. 测试与 DoD

| 层级 | 要求 |
|------|------|
| 单元 | Settings strip/缺失/布尔；各 require_*；safe_error_message；Milvus 工厂参数；路径相对解析 |
| 静态 | `check_config_hygiene.py` **必过** |
| 冒烟 | `smoke_config.py` **必过**（允许 mock 远端） |
| 回归 | 不改评估阈值、检索 top_k、业务路由 |

**合并 DoD：** hygiene ✅ + 相关单测 ✅ + smoke ✅ + CONFIG/example 已更新。

---

## 9. 实施分期（供 Tasks）

| 阶段 | 内容 | 退出 |
|------|------|------|
| P1 | `settings.py` + `.env.example` + `docs/CONFIG.md` + gitignore + requirements | 契约可读 |
| P2 | Milvus 工厂 + 全引用替换 | AC-M* |
| P3 | main/splitter/common_utils 路径 | AC-P* |
| P4 | my_llm 惰性工厂 + 入口 require + tools 开关 | AC-K*、B/E |
| P5 | hygiene + smoke_config | AC-C* |

Tasks 阶段遵守宪法：单任务 ≤3 文件。

---

## 10. 风险与缓解（已选方案，无「或」）

| 风险 | 缓解（唯一） |
|------|----------------|
| import 时连 Milvus | 全面改为 `get_milvus_client()` |
| import 时建 LLM | 惰性工厂（D8）；入口先 require |
| 旧课程 `.env` 缺新变量 | CONFIG 迁移节：列出新增 `MILVUS_*` / `RAG_*` / 开关 |
| hygiene 误报 | 仅排除 `docs/**/*.md` 说明文字；`.py` / `.env.example` 严格扫 |

---

## 11. Spec 验收追溯总表

| Spec ID | Plan | 设计摘要 | 验证 |
|---------|------|----------|------|
| AC-K1 | §6.1 | Settings + 惰性工厂 | smoke |
| AC-K2 | §6.1 | require_* + 无备用 Key | 单测 |
| AC-K3 | §3.3 §6.1 | safe_error_message | 单测 |
| AC-K4 | §5 §6.1 | gitignore + example + hygiene | 脚本 |
| AC-M1 | §6.2 | MILVUS_* 工厂 | 单测/集成 |
| AC-M2 | §6.2 | 重启换 env | 单测+附录 |
| AC-M3 | §6.2 | require_milvus | 单测 |
| AC-M4 | §6.2 | 安全包装 + mock 认证失败单测 | 单测 |
| AC-M5 | §6.2 | 删写死值 + hygiene | 脚本 |
| AC-P1 | §6.3 | RAG_* 路径 | 冒烟 |
| AC-P2 | §6.3 | 仅 env | 附录 |
| AC-P3 | §6.3 | require_paths | 单测 |
| AC-P4 | §4.3 §6.3 | PROJECT_ROOT | 单测 |
| AC-P5 | §6.3 | 清绝对路径 + hygiene | 脚本 |
| AC-C1 | §6.4 | smoke_config.py | 脚本 |
| AC-C2 | §6.4 | docs/CONFIG.md | 评审 |
| AC-C3 | §6.4 | hygiene 必跑 | 脚本 |
| B-1…B-7 | §6.5 | 见上 | 单测 |
| E-1…E-6 | §3.3 §6.5 | 见上 | 单测+文档 |

**覆盖结论：** 17 条 AC + 边界/异常均有**唯一**设计映射。

---

## 12. 相对 v1.0.0 的闭合说明

| v1.0.0 问题 | v1.1.0 处理 |
|-------------|-------------|
| Pydantic 或等价 | → 锁定 Pydantic Settings |
| 升级 env_utils 或新建 settings | → 新建 settings.py |
| CONFIG 路径二选一 | → docs/CONFIG.md |
| PROJECT_ROOT 含糊 | → 锁定包目录 |
| 异常名可调整 | → 固定两异常类 |
| 开关或「实际调用」双轨 | → 只认开关；建库强制多模态开 |
| splitter/common_utils 多方案 | → 只读 Settings / 显式参数 |
| my_llm 延迟或先 require | → 惰性工厂 + 入口 require（组合为唯一策略） |
| BASE_URL 可空 | → openai/alibaba 启用时 BASE_URL 必填 |
| AC-C1/C3 验证形态游移 | → smoke 脚本 + hygiene 必跑 |
| PathProvider 图文不符 | → 删除该类，路径即 Settings 字段 |

---

## 13. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-03-13 | 首版 Plan（存在未拍板分叉） |
| 1.1.0 | 2026-03-13 | Locked：闭合分叉与矛盾；可进入 Tasks |

---

**下一步（SDD）：** 生成 `docs/tasks.md`（按 §9 分期，每任务 ≤3 文件，完成标准可独立验证）。
