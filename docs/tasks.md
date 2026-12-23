# Tasks：密钥、向量库连接与路径全部配置外置

| 项 | 内容 |
|----|------|
| 任务清单 ID | TASKS-CFG-EXT-001 |
| 版本 | 1.0.0 |
| 对应 Plan | `docs/plan.md` **v1.1.0（Locked）** |
| 对应 Spec | `docs/spec.md` **v1.1.0** |
| 约定 | 每任务 ≤3 个文件；仅实现 Plan 已写方案；禁止改业务路由/评估阈值/检索 top_k |
| 路径前缀 | 未特殊说明时，代码路径相对于 `代码/Multimodal_RAG/`；文档相对于仓库 `docs/` |

**执行顺序：** 按 Task ID 数字序；有「依赖任务」的必须先完成依赖。

---

## Task T01 — 锁定 pydantic-settings 依赖

**任务名称：** 将 `pydantic-settings` 写入依赖清单  

**计划依据：** Plan D1、§2、§5 `requirements.txt`  

**依赖任务：** 无  

**允许修改的文件：**
1. `代码/requirements.txt`

**实施内容：**
- 若尚未包含，则增加 `pydantic-settings`（版本与现有 `pydantic` 兼容，例如与仓库已有 pydantic v2 对齐的合理下限）。
- 不删除、不升级无关大型依赖（torch 等）。

**完成标准：**
- `requirements.txt` 中可检索到 `pydantic-settings`。
- 未改动 Spec/Plan 范围外的依赖意图。

**验证命令：**
```bash
grep -n "pydantic-settings" "代码/requirements.txt"
```

**禁止扩展范围：**
- 禁止借机大范围整理/升级整个依赖树。
- 禁止引入 Vault、Redis、Langfuse 等。

---

## Task T02 — 实现 Settings 核心与单测

**任务名称：** 新建 `utils/settings.py` 与基础单测  

**计划依据：** Plan D1–D6、D9–D10、D15、§3.3、§4；Spec AC-K2、AC-P3、AC-M3、B-4、E-1–E-3  

**依赖任务：** T01  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/settings.py`（新建）
2. `代码/Multimodal_RAG/tests/test_settings.py`（新建；若无 `tests/` 目录则创建）

**实施内容：**
- 使用 Pydantic Settings：`load_dotenv(override=True)` 后加载。
- `PROJECT_ROOT` = `Multimodal_RAG` 包目录；相对路径相对该根解析。
- 实现字段与 Plan §4.1 一致（含开关默认值、`strip`、空串视为未配置）。
- 实现：`ConfigMissingError`、`ConfigInvalidError`、`safe_error_message()`。
- 实现：`require_llm_keys`、`require_embedding_keys`、`require_search_keys`、`require_milvus`、`require_paths`（只认环境开关）。
- 提供 `get_settings()`（进程内缓存启动时快照即可；不要求热更新）。
- 单测覆盖：strip、缺 Key 抛错、openai 时 BASE_URL 必填、多模态开关、web search 开关、路径相对解析、`safe_error_message` 脱敏。

**完成标准：**
- 上述函数与异常存在且可 import。
- `tests/test_settings.py` 全部通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings.py -q
```

**禁止扩展范围：**
- 禁止在本任务修改 `my_llm.py` / Milvus / `main.py`。
- 禁止实现热更新、配置 UI、路径 jail。

---

## Task T03 — .env.example 与 gitignore

**任务名称：** 提交占位模板并忽略真实 `.env`  

**计划依据：** Plan D3、D17；Spec AC-K4、AC-C2、BR-6  

**依赖任务：** T02（字段名以 Settings 为准）  

**允许修改的文件：**
1. `代码/Multimodal_RAG/.env.example`（新建）
2. `代码/Multimodal_RAG/.gitignore`（新建或修改；若选择改仓库根 `.gitignore` 则本任务只改根目录那一个，二选一且仅 1 个 gitignore 文件）

**实施内容：**
- `.env.example` 列出 Plan §4.1 全部变量，值为明显占位符（如 `your-openai-api-key`、`http://127.0.0.1:19530`）。
- 确保 `.env` 被 gitignore。
- 不写入任何真实密钥或课程机真实 IP 口令。

**完成标准：**
- 存在 `.env.example` 且无真实机密。
- `git check-ignore -v` 对 `.env` 生效（在对应目录下）。

**验证命令：**
```bash
test -f "代码/Multimodal_RAG/.env.example"
grep -n "MILVUS_URI\|RAG_OUTPUT_DIR\|OPENAI_API_KEY" "代码/Multimodal_RAG/.env.example"
cd "代码/Multimodal_RAG" && (git check-ignore -v .env || true)
```

**禁止扩展范围：**
- 禁止提交真实 `.env`。
- 禁止编写 hygiene/smoke 脚本（后续任务）。

---

## Task T04 — 撰写 CONFIG 运维文档

**任务名称：** 新建 `docs/CONFIG.md`  

**计划依据：** Plan D3、D12、BR-8、BR-10；Spec AC-C2、E-6  

**依赖任务：** T02、T03  

**允许修改的文件：**
1. `docs/CONFIG.md`（新建）

**实施内容：**
- 变量表、能力→必填对照、重启后生效说明。
- 声明 `MILVUS_DB_NAME` 当前不使用、可留空。
- 迁移说明：新增 `MILVUS_*`、`RAG_*`、开关项。
- 预留「附录：人工冒烟确认清单」标题（条目可在 T19 补全，本任务至少列出三联检查框骨架）。

**完成标准：**
- 文档含必填对照与「须重启」说明，占位符示例无真实机密。

**验证命令：**
```bash
grep -n "重启\|MILVUS_URI\|ENABLE_WEB_SEARCH\|必填" "docs/CONFIG.md"
```

**禁止扩展范围：**
- 禁止改业务代码。
- 禁止写成实现教程替代 Plan（只写运维如何配置）。

---

## Task T05 — env_utils 薄兼容层

**任务名称：** `env_utils` 改为从 Settings 取值  

**计划依据：** Plan D2  

**依赖任务：** T02  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/env_utils.py`

**实施内容：**
- 保留对外旧常量名（`OPENAI_API_KEY` 等），内部改为读取 `get_settings()` 对应字段。
- 删除本文件内重复的、与 Settings 冲突的独立 `load_dotenv` 逻辑（或仅委托 Settings 已加载状态，避免双套真相）。
- 不在此文件实现 require_*（已在 settings）。

**完成标准：**
- `from utils.env_utils import OPENAI_API_KEY` 仍可用。
- 值与 Settings 一致（单测或手工对比）。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -c "from utils.settings import get_settings; from utils import env_utils; s=get_settings(); assert env_utils.ALIBABA_API_KEY == s.alibaba_api_key or (not s.alibaba_api_key and not env_utils.ALIBABA_API_KEY)"
```

**禁止扩展范围：**
- 禁止修改 `my_llm.py`（下一阶段）。
- 禁止新增第二套配置模型。

---

## Task T06 — Milvus 惰性工厂去硬编码

**任务名称：** `collections_operator` 改为 Settings 驱动的 `get_milvus_client`  

**计划依据：** Plan D14、§5；Spec AC-M1、AC-M3、AC-M5  

**依赖任务：** T02  

**允许修改的文件：**
1. `代码/Multimodal_RAG/milvus_db/collections_operator.py`
2. `代码/Multimodal_RAG/tests/test_milvus_client_factory.py`（新建）

**实施内容：**
- 删除 URI/user/password 字面量。
- 实现 `get_milvus_client()`：调用 `require_milvus()` 后用 Settings 构造 `MilvusClient`；`MILVUS_DB_NAME` 非空才传入。
- 进程内惰性单例；无字面量回退。
- **本任务起废弃模块级 `client` 常量**；若暂留兼容，只允许 `client` 变为调用 `get_milvus_client()` 的别名且不得含默认 IP——推荐直接删除并由后续任务改 import。
- 单测：mock Settings/缺省 env 时 `require` 失败；有配置时构造参数等于 Settings（可用 mock 掉真实 MilvusClient）。

**完成标准：**
- 源码中不再出现 `39.100.64.14` 或 `password="Milvus"`。
- 工厂单测通过。

**验证命令：**
```bash
grep -R "39.100.64.14\|password=\"Milvus\"" "代码/Multimodal_RAG/milvus_db" || true
cd "代码/Multimodal_RAG" && python -m pytest tests/test_milvus_client_factory.py -q
```

**禁止扩展范围：**
- 禁止改 Collection Schema / BM25 参数。
- 禁止本任务改完所有调用方（交给 T07–T09）。

---

## Task T07 — 切换 db_operator / db_retriever 至工厂

**任务名称：** Milvus 数据层改用 `get_milvus_client()`  

**计划依据：** Plan D14、§5  

**依赖任务：** T06  

**允许修改的文件：**
1. `代码/Multimodal_RAG/milvus_db/db_operator.py`
2. `代码/Multimodal_RAG/milvus_db/db_retriever.py`

**实施内容：**
- 将 `from ... import client` 改为使用 `get_milvus_client()`（或构造时注入 client）。
- 不改变检索算法与字段。

**完成标准：**
- 两文件不再依赖模块级写死 `client` 常量（除非其等于工厂）。
- 模块可 import（在未配 Milvus 时允许延迟到调用才失败）。

**验证命令：**
```bash
grep -n "get_milvus_client\|collections_operator" "代码/Multimodal_RAG/milvus_db/db_operator.py" "代码/Multimodal_RAG/milvus_db/db_retriever.py"
cd "代码/Multimodal_RAG" && python -c "import milvus_db.db_operator, milvus_db.db_retriever"
```

**禁止扩展范围：**
- 禁止改 hybrid 权重、top_k 默认业务语义。
- 禁止改 `main.py`。

---

## Task T08 — 切换 search_node / save_context 至工厂

**任务名称：** 图检索与上下文写入改用 Milvus 工厂  

**计划依据：** Plan D14、§5  

**依赖任务：** T06  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/search_node.py`
2. `代码/Multimodal_RAG/graph/save_context.py`

**实施内容：**
- Milvus 访问改为 `get_milvus_client()`。
- **本任务不改** `embedding` 的 import 方式（留 T15）；若 `save_context` 仅改 client 即可。

**完成标准：**
- 两文件 Milvus 入口走工厂。
- 可 import。

**验证命令：**
```bash
grep -n "get_milvus_client" "代码/Multimodal_RAG/graph/search_node.py" "代码/Multimodal_RAG/graph/save_context.py"
cd "代码/Multimodal_RAG" && python -c "import graph.search_node, graph.save_context"
```

**禁止扩展范围：**
- 禁止改检索路由逻辑、评估阈值。
- 禁止在本任务重构整个 save_context 异步模型。

---

## Task T09 — 切换 tools / evaluate_self 至工厂并约束搜索开关

**任务名称：** 工具与评估脚本的 Milvus/搜索配置门禁  

**计划依据：** Plan D14、D6；Spec B-1、AC-K2  

**依赖任务：** T06、T02  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/tools.py`
2. `代码/Multimodal_RAG/evaluate/evaluate_self.py`

**实施内容：**
- Milvus 改为 `get_milvus_client()`。
- `my_search`：当 `ENABLE_WEB_SEARCH` 不为 true 时，拒绝搜索并给出明确配置类/能力关闭提示；为 true 时 `require_search_keys` 后再调用智谱（智谱 client 若仍用旧 import，可暂保留到 T14，但必须先 require）。
- `evaluate_self` 使用工厂获取 client。

**完成标准：**
- `ENABLE_WEB_SEARCH=false` 时调用搜索工具不会静默使用空 Key「假成功」。
- Milvus 走工厂。

**验证命令：**
```bash
grep -n "get_milvus_client\|ENABLE_WEB_SEARCH\|require_search" "代码/Multimodal_RAG/graph/tools.py"
cd "代码/Multimodal_RAG" && ENABLE_WEB_SEARCH=false python -c "
from graph.tools import my_search
r = my_search.invoke({'query':'test'})
print(r[:200] if isinstance(r,str) else r)
"
```

**禁止扩展范围：**
- 禁止实现 Egress Proxy / 域名白名单。
- 禁止改 Ragas 指标集合。

---

## Task T10 — 建库入口路径与启动校验

**任务名称：** `main.py` 路径外置 + require  

**计划依据：** Plan D11、§3.2、§5；Spec AC-P1–P3、AC-C1  

**依赖任务：** T02、T06  

**允许修改的文件：**
1. `代码/Multimodal_RAG/main.py`

**实施内容：**
- 删除 `E:\my_project\...` 等绝对路径。
- 使用 `get_settings()` 的 `rag_output_dir` / `rag_images_dir`。
- 在 `create_interface`/`launch` 或 `__main__` 启动前调用 `require_paths`、`require_embedding_keys`、`require_milvus`；捕获 `ConfigMissingError` 时展示安全文案（不打印密钥）。
- `MarkdownDirSplitter` 传入 Settings 图片目录。

**完成标准：**
- `main.py` 无个人盘符绝对路径字面量。
- 缺 `RAG_OUTPUT_DIR` 时启动建库能力失败且提示路径类配置。

**验证命令：**
```bash
grep -n "E:\\\\\|RAG_\|require_paths\|get_settings" "代码/Multimodal_RAG/main.py"
cd "代码/Multimodal_RAG" && env -u RAG_OUTPUT_DIR -u RAG_IMAGES_DIR python -c "
from utils.settings import require_paths, ConfigMissingError
try:
  require_paths()
  raise SystemExit('should have failed')
except ConfigMissingError as e:
  print('ok', e)
"
```

**禁止扩展范围：**
- 禁止改 Gradio 布局/业务文案以外的解析算法。
- 禁止路径 jail（`..` 规则另规格）。

---

## Task T11 — splitter 演示入口只读 Settings

**任务名称：** 清除 `splitter_md` 中生效绝对路径默认  

**计划依据：** Plan D11；Spec AC-P5  

**依赖任务：** T02、T10  

**允许修改的文件：**
1. `代码/Multimodal_RAG/splitters/splitter_md.py`

**实施内容：**
- `__main__` 中删除 `E:\my_project\...`；改为 `require_paths()` 后读 Settings。
- 构造器仍接收 `images_output_dir` 参数（由调用方传入）；不设个人绝对路径默认值。
- 不在本任务强制改 embedding 获取方式（若 `__main__` 触发入库再另说；保持最小改动）。

**完成标准：**
- 文件中无 `E:\my_project` 作为生效代码路径。

**验证命令：**
```bash
grep -n "E:\\\\\|get_settings\|require_paths" "代码/Multimodal_RAG/splitters/splitter_md.py"
```

**禁止扩展范围：**
- 禁止改切分算法 / SemanticChunker 策略。
- 禁止大重构 splitter 类层次。

---

## Task T12 — common_utils 去除绝对路径默认

**任务名称：** 清理 `common_utils` 硬编码目录  

**计划依据：** Plan D11；Spec AC-P5  

**依赖任务：** T02  

**允许修改的文件：**
1. `代码/Multimodal_RAG/utils/common_utils.py`

**实施内容：**
- 删除或改写 `directory_to_delete = "E:\\..."` 这类生效默认。
- 删除目录类函数改为**显式参数**传入路径；调用方未改导致的破坏若在本文件外，仅保证本文件不再含个人绝对路径默认（若存在本文件内自调用，一并改为参数）。

**完成标准：**
- `common_utils.py` 无 `E:\` 业务路径字面量。

**验证命令：**
```bash
grep -n "E:\\\\\|/root/autodl" "代码/Multimodal_RAG/utils/common_utils.py" || true
```

**禁止扩展范围：**
- 禁止改绘图/日志无关逻辑的行为语义。
- 禁止借机做路径 jail。

---

## Task T13 — my_llm 惰性工厂

**任务名称：** LLM/嵌入/智谱客户端改为惰性获取  

**计划依据：** Plan D7、D8、D9、D10；Spec AC-K1、AC-K2  

**依赖任务：** T02、T05  

**允许修改的文件：**
1. `代码/Multimodal_RAG/my_llm.py`
2. `代码/Multimodal_RAG/tests/test_my_llm_factory.py`（新建）

**实施内容：**
- 实现 `get_llm()`、`get_multimodal_llm()`、`get_embedding()`、`get_zhipu_client()`。
- **禁止** import 模块时构造客户端。
- `get_multimodal_llm` / `get_embedding`：若 `ENABLE_MULTIMODAL` 为 false，抛 `ConfigMissingError` 或明确的能力关闭错误（与 Plan D7 一致）。
- 内部先 `require_*` 再构造；凭证只来自 Settings。
- 单测：mock Settings，断言未 require 前不构造；缺 Key 失败。

**完成标准：**
- `import my_llm` 不发起网络、不要求已配置齐 Key。
- 工厂单测通过。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python -c "import my_llm; print('imported', hasattr(my_llm,'get_llm'))"
cd "代码/Multimodal_RAG" && python -m pytest tests/test_my_llm_factory.py -q
```

**禁止扩展范围：**
- 禁止更换模型名/温度等业务默认（除非仅因惰性化必须移动的字面量）。
- 禁止接入 Langfuse。

---

## Task T14 — 问答入口改为工厂 + require

**任务名称：** `workflow` / `workflow_gradio` 接入 Settings 门禁与惰性 LLM  

**计划依据：** Plan §3.2、D8；Spec AC-K1、AC-K2  

**依赖任务：** T13、T06  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/workflow.py`
2. `代码/Multimodal_RAG/graph/workflow_gradio.py`

**实施内容：**
- 将 `from my_llm import llm, multiModal_llm` 改为调用 `get_llm()` / `get_multimodal_llm()`（在节点内或入口缓存局部变量）。
- 在 `execute_graph` / Gradio 启动或首次问答前：`require_llm_keys`；若多模态开则 `require_embedding_keys`；`require_milvus`；若开搜索则 `require_search_keys`。
- 捕获配置错误，向用户展示 `safe_error_message` 结果。
- 不改图拓扑、评估阈值、人审文案业务含义。

**完成标准：**
- 两文件不再在 import 期依赖已构造的全局 `llm` 实例。
- 缺 `OPENAI_API_KEY` 时进入问答会得到配置缺失错误而非含糊 SDK 错误（在已调用 require 的入口上）。

**验证命令：**
```bash
grep -n "get_llm\|get_multimodal_llm\|require_llm_keys\|require_milvus" "代码/Multimodal_RAG/graph/workflow.py" "代码/Multimodal_RAG/graph/workflow_gradio.py"
cd "代码/Multimodal_RAG" && python -c "import graph.workflow, graph.workflow_gradio"
```

**禁止扩展范围：**
- 禁止合并双 workflow 为单一真相源（属其它改进项）。
- 禁止改人审阈值 0.7、路由条件。

---

## Task T15 — 其余模块切换至 LLM/嵌入工厂

**任务名称：** evaluate_node / embeddings_utils / save_context 使用惰性嵌入与 LLM  

**计划依据：** Plan D8、§5  

**依赖任务：** T13、T08  

**允许修改的文件：**
1. `代码/Multimodal_RAG/graph/evaluate_node.py`
2. `代码/Multimodal_RAG/utils/embeddings_utils.py`
3. `代码/Multimodal_RAG/graph/save_context.py`

**实施内容：**
- `evaluate_node`：`get_llm()` / `get_embedding()`。
- `embeddings_utils`：API Key 来自 Settings（或 get_settings），禁止假设 env_utils 旁路。
- `save_context`：`embedding.embed_query` 改为 `get_embedding().embed_query`。

**完成标准：**
- 三文件无 `from my_llm import llm, embedding` 形式的瞬时全局实例依赖（工厂除外）。
- 可 import。

**验证命令：**
```bash
grep -n "get_embedding\|get_llm\|get_settings" "代码/Multimodal_RAG/graph/evaluate_node.py" "代码/Multimodal_RAG/utils/embeddings_utils.py" "代码/Multimodal_RAG/graph/save_context.py"
cd "代码/Multimodal_RAG" && python -c "import graph.evaluate_node, utils.embeddings_utils, graph.save_context"
```

**禁止扩展范围：**
- 禁止改 Ragas 指标选型。
- 禁止改 DashScope RPM 限流算法（仅 Key 来源）。

---

## Task T16 — splitter / db_operator / tools 收尾工厂引用

**任务名称：** 清理剩余 `my_llm` 全局实例引用  

**计划依据：** Plan D8、§5  

**依赖任务：** T13、T09  

**允许修改的文件：**
1. `代码/Multimodal_RAG/splitters/splitter_md.py`
2. `代码/Multimodal_RAG/milvus_db/db_operator.py`
3. `代码/Multimodal_RAG/graph/tools.py`

**实施内容：**
- `splitter_md` / `db_operator`：嵌入与多模态改为 `get_embedding` / `get_multimodal_llm`。
- `tools.py`：智谱改为 `get_zhipu_client()`（与 T09 搜索开关衔接）。
- 若某文件在前任务已改完，本任务仅做确认性最小 diff（保持 ≤3 文件）。

**完成标准：**
```bash
# 下列模式在业务 .py 中不应再出现（测试与注释除外）
grep -R "from my_llm import llm\|from my_llm import embedding\|from my_llm import multiModal_llm\|from my_llm import zhipuai_client" "代码/Multimodal_RAG" --include="*.py" | grep -v tests || true
```
- 退出时无匹配业务引用（或仅剩可接受的 type-check 注释）。

**验证命令：**
```bash
grep -R "from my_llm import llm\|from my_llm import embedding\|from my_llm import multiModal_llm\|from my_llm import zhipuai_client" "代码/Multimodal_RAG" --include="*.py" | grep -v "/tests/" || echo "CLEAN"
```

**禁止扩展范围：**
- 禁止改切分/入库业务规则。
- 禁止新增模型供应商。

---

## Task T17 — 配置卫生扫描脚本

**任务名称：** 实现 `check_config_hygiene.py`  

**计划依据：** Plan D13、D16；Spec AC-C3、AC-K4、AC-M5、AC-P5  

**依赖任务：** T06、T10、T11、T12（硬编码已清除后再扫，避免必红）  

**允许修改的文件：**
1. `代码/Multimodal_RAG/scripts/check_config_hygiene.py`（新建）
2. `代码/Multimodal_RAG/scripts/__init__.py`（可选新建空文件；若不算则只建脚本 1 个文件）

**实施内容：**
- 扫描 `Multimodal_RAG` 下 `.py` 与 `.env.example`：拒绝 `39.100.`、`password="Milvus"`、`E:\\my_project`、`/root/autodl` 等模式；可排除 `docs/**/*.md`。
- 发现违规：打印路径与行号，`sys.exit(1)`。
- 通过：`exit 0`。

**完成标准：**
- 在当前已完成前置任务的代码树上脚本退出码为 0。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python scripts/check_config_hygiene.py
```

**禁止扩展范围：**
- 禁止做全仓库密钥熵检测 SaaS 集成。
- 禁止修改业务逻辑文件（本任务只加脚本）。

---

## Task T18 — 冒烟脚本 smoke_config.py

**任务名称：** 实现配置三联冒烟（可 mock）  

**计划依据：** Plan D12；Spec AC-C1  

**依赖任务：** T10、T13、T14、T06  

**允许修改的文件：**
1. `代码/Multimodal_RAG/scripts/smoke_config.py`（新建）
2. `docs/CONFIG.md`（仅附录清单补全）

**实施内容：**
- 脚本检查：Settings 可加载；在提供测试 env 或 mock 下验证 require 分组；可选 mock MilvusClient/LLM 构造参数来自 Settings；写盘到临时 `RAG_*` 目录（创建+写入探针文件即可）。
- `CONFIG.md` 附录列出人工确认勾选项（与脚本步骤对应）。

**完成标准：**
- 在文档所述最小 env（可用 mock 模式环境变量如 `SMOKE_MOCK=1`）下脚本退出 0。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && SMOKE_MOCK=1 python scripts/smoke_config.py
grep -n "冒烟\|清单\|AC-C1" "docs/CONFIG.md"
```

**禁止扩展范围：**
- 禁止强制要求真实付费 API 才能绿（mock 模式必须可用）。
- 禁止测试业务问答正确性（属 RAG 质量，非本 Spec）。

---

## Task T19 — 总验收门禁复核

**任务名称：** 对照 Spec 跑齐静态+单测+冒烟  

**计划依据：** Plan §8 DoD；Spec §9 验收总表  

**依赖任务：** T01–T18  

**允许修改的文件：**
1. （默认无代码改动）若复核失败，仅允许提交**缺陷修复**且仍遵守「单次 ≤3 文件」——本任务记录为验证任务；修复应开子任务 T19a/b，文件仍受限。

**实施内容：**
- 执行 hygiene、settings/milvus/my_llm 单测、smoke。
- 人工快速过 AC 追溯表（Plan §11），在 `docs/CONFIG.md` 或单独 `docs/validate-cfg-ext.md` 勾选——**若新建 validate 文件则计入本任务唯一文档文件**。

**完成标准：**
- 下列命令均为 0；无已知 AC 缺口。

**验证命令：**
```bash
cd "代码/Multimodal_RAG" && python scripts/check_config_hygiene.py
cd "代码/Multimodal_RAG" && python -m pytest tests/test_settings.py tests/test_milvus_client_factory.py tests/test_my_llm_factory.py -q
cd "代码/Multimodal_RAG" && SMOKE_MOCK=1 python scripts/smoke_config.py
```

**禁止扩展范围：**
- 禁止开始下一 P0（Langfuse、路径 jail 等）。
- 禁止「顺手」重构 GraphRAG。

---

## 依赖关系总览

```
T01 → T02 → T03 → T04
         ↓
        T05
         ↓
T02 → T06 → T07
         ├→ T08
         └→ T09
T02 → T10 → T11
T02 → T12
T02+T05 → T13 → T14
              → T15
              → T16
T06+T10+T11+T12 → T17
T10+T13+T14+T06 → T18
T01…T18 → T19
```

无循环依赖。

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.0.0 | 2026-03-13 | 首版：由 Plan v1.1.0 拆为 T01–T19 |

---

**下一步（SDD Implement）：** 按 T01 起逐项执行；每完成一项运行该任务「验证命令」后再进入下一项。
