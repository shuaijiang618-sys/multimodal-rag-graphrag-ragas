import asyncio

from langchain_core.messages import ToolMessage

from graph.my_state import MultiModalRAGState
from utils.capability_registry import retriever_registry
from utils.embeddings_utils import call_dashscope_once
from utils.filter_safety import FilterValidationError
from utils.langfuse_tracing import set_span_attributes
from utils.log_utils import log


def _get_retriever():
    return retriever_registry.resolve("retriever.kb_default")

#  自定义是为了替代：由LangGraph框架自带的ToolNode（有大模型动态传参 来调用工具）
class SearchContextToolNode:
    """自定义类，来执行搜索上下文工具"""

    def __init__(self, tools: list) -> None:
        self.tools_by_name = {tool.name: tool for tool in tools}

    # def __call__(self, inputs: dict):
    #     if messages := inputs.get("messages", []):
    #         message = messages[-1]
    #     else:
    #         raise ValueError("No message found in input")
    #     outputs = []
    #     for tool_call in message.tool_calls:
    #         if tool_call["args"] and 'query' in tool_call["args"]:
    #             query = tool_call["args"]["query"]
    #             log.info(f"开始从上下文中检索：{query}")
    #         else:
    #             query = inputs.get('input_text')
    #         tool_result = self.tools_by_name[tool_call["name"]].invoke(
    #             {'query': query}
    #             # {'query': query, 'user_name': inputs.get('user')}
    #         )
    #         outputs.append(
    #             ToolMessage(
    #                 content=tool_result,
    #                 name=tool_call["name"],
    #                 tool_call_id=tool_call["id"],
    #             )
    #         )
    #     return {"messages": outputs}

    ''' 修改的代码 开始'''

    # 10月18日的代码基础上，修改了一下 因为Tool为异步的，所以调用也必须是异步。

    async def __call__(self, inputs: dict):
        if messages := inputs.get("messages", []):
            message = messages[-1]
        else:
            raise ValueError("No message found in input")

        outputs = []

        # 并行执行所有工具调用
        tasks = []
        for tool_call in message.tool_calls:
            if tool_call.get("args") and 'query' in tool_call["args"]:
                query = tool_call["args"]["query"]
                log.info(f"开始从上下文中检索：{query}")
            else:
                query = inputs.get('input_text')

            # 使用异步调用
            task = self.tools_by_name[tool_call["name"]].ainvoke(
                {'query': query, 'user_name': inputs.get('user')}
            )
            tasks.append((tool_call, task))

        # 等待所有异步调用完成
        tool_results = await asyncio.gather(*[task for _, task in tasks], return_exceptions=True)

        for (tool_call, _), tool_result in zip(tasks, tool_results):
            if isinstance(tool_result, FilterValidationError):
                log.warning("FilterValidationError in search_context")
                tool_result = tool_result.user_message
            elif isinstance(tool_result, Exception):
                tool_result = f"工具执行错误: {str(tool_result)}"

            outputs.append(
                ToolMessage(
                    content=str(tool_result),
                    name=tool_call["name"],
                    tool_call_id=tool_call["id"],
                )
            )

        return {"messages": outputs}


def _field(raw, *keys):
    for k in keys:
        if isinstance(raw, dict):
            v = raw.get(k)
        elif hasattr(raw, "get"):
            v = raw.get(k)
        else:
            v = getattr(raw, k, None)
        if v is not None:
            return v
    return None


def _raw_to_hit(raw):
    """Map Milvus/raw hit → Hit (Plan D19); skip if doc_id/text missing."""
    from utils.retriever_rerank import Hit

    doc_id = _field(raw, "doc_id", "id", "pk", "filename")
    text = _field(raw, "text", "content", "page_content")
    if doc_id is None or text is None:
        return None
    score_raw = _field(raw, "score", "distance")
    try:
        score = float(score_raw) if score_raw is not None else 0.0
    except (TypeError, ValueError):
        score = 0.0
    return Hit(doc_id=str(doc_id), text=str(text), score=score)


def retriever_node(state: MultiModalRAGState):
    """检索 知识库并返回（经 rewrite→search→rerank 管线，Plan D18）。"""
    from utils.resilient_call import resilient_call
    from utils.retr_pipeline import retrieve_with_rewrite_rerank
    from utils.settings import get_settings

    settings = get_settings()
    only_image = state.get("input_type") == "only_image"
    query = state.get("input_text") or ""

    if only_image:
        log.info(f"开始从知识库中检索图片：{state.get('input_image')}")
        input_data = [{"image": state.get("input_image")}]
    else:
        input_data = [{"text": query}]
    ok, embedding, status, retry_after = call_dashscope_once(input_data)

    raw_by_id: dict = {}

    def search_fn(q2: str):
        limit = settings.retr_top_k
        if only_image:
            results = resilient_call(
                lambda: _get_retriever().dense_search(embedding, limit=limit),
                timeout_ms=settings.dep_timeout_milvus_ms,
                max_retries=settings.dep_max_retries,
                dep_name="milvus",
            )
        else:
            results = resilient_call(
                lambda: _get_retriever().hybrid_search(embedding, q2, limit=limit),
                timeout_ms=settings.dep_timeout_milvus_ms,
                max_retries=settings.dep_max_retries,
                dep_name="milvus",
            )
        hits = []
        for raw in results or []:
            hit = _raw_to_hit(raw)
            if hit is None:
                continue
            raw_by_id[hit.doc_id] = raw
            hits.append(hit)
        return hits

    final_hits = retrieve_with_rewrite_rerank(
        query,
        search_fn,
        rewrite_enabled=settings.retr_rewrite_enabled,
        rerank_enabled=settings.retr_rerank_enabled,
        top_k=settings.retr_top_k,
    )
    log.info(f"从知识库中检索到的结果：{final_hits}")

    images = []
    docs = []
    for h in final_hits:
        raw = raw_by_id.get(h.doc_id)
        if raw is not None:
            if _field(raw, "category") == "image":
                images.append(_field(raw, "image_path"))
            docs.append(
                {
                    "text": _field(raw, "text") or h.text,
                    "category": _field(raw, "category"),
                    "image_path": _field(raw, "image_path"),
                    "filename": _field(raw, "filename"),
                }
            )
        else:
            docs.append(
                {
                    "text": h.text,
                    "category": None,
                    "image_path": None,
                    "filename": h.doc_id,
                }
            )

    set_span_attributes({
        "hit_count": len(docs),
        "hit_preview": [str(d.get("text") or "") for d in docs],
    })

    return {"context_retrieved": docs, "images_retrieved": images}

