
from langchain_core.tools import tool
from pydantic import BaseModel, Field
from pymilvus import AnnSearchRequest, WeightedRanker

from graph.evaluate_node import rag_evaluator
from milvus_db.collections_operator import get_milvus_client, CONTEXT_COLLECTION_NAME

from my_llm import get_zhipu_client
from utils.embeddings_utils import call_dashscope_once
import time

from utils.filter_safety import FilterValidationError, build_user_eq_filter
from utils.langfuse_tracing import set_span_attributes
from utils.log_utils import log
from utils.long_term_memory import combine_user_and_ttl_filter
from utils.settings import get_settings, require_search_keys, ConfigMissingError, safe_error_message


@tool('search_context', parse_docstring=True)
async def search_context(query: str=None, user_name: str=None) -> str:
    """
    根据用户的输入，检索与查询相关的历史上下文信息，然后给出正确的回答。

    Args:
        query: (可选)用户刚刚输入的文本内容。
        user_name: 当前的用户名（必填；非法则失败，不全库检索）。

    Returns:
        从历史上下文中检索到的结果。

    """
    settings = get_settings()
    # Prefer scoped_user from middleware context when caller passed plain user_name
    filter_user = user_name
    try:
        from utils.tenant_context import get_tenant_id, scoped_user_id

        tenant = get_tenant_id()
        if tenant and user_name and "__" not in str(user_name):
            filter_user = scoped_user_id(tenant, user_name)
    except Exception:
        filter_user = user_name
    try:
        filter_expr = combine_user_and_ttl_filter(
            filter_user,
            int(time.time() * 1000),
            settings.ctx_memory_ttl_seconds,
        )
    except FilterValidationError:
        raise
    except Exception:
        # Fallback to user-only filter if TTL combine fails unexpectedly
        filter_expr = build_user_eq_filter(filter_user)

    input_data = [{'text': query}]
    ok, embedding, status, retry_after = call_dashscope_once(input_data)

    dense_search_params = {"metric_type": "IP", "params": {"nprobe": 10}}
    dense_req = AnnSearchRequest(
        [embedding], "context_dense", dense_search_params, limit=3, expr=filter_expr
    )
    sparse_search_params = {"metric_type": "BM25", 'params': {'drop_ratio_search': 0.2}}
    sparse_req = AnnSearchRequest(
        [query], "context_sparse", sparse_search_params, limit=3, expr=filter_expr
    )

    rerank = WeightedRanker(1.0, 1.0)
    try:
        from utils.resilient_call import DependencyExhaustedError, resilient_call

        def _hybrid():
            return get_milvus_client().hybrid_search(
                collection_name=CONTEXT_COLLECTION_NAME,
                reqs=[sparse_req, dense_req],
                ranker=rerank,
                limit=3,
                output_fields=["context_text"],
            )

        res = resilient_call(
            _hybrid,
            timeout_ms=settings.dep_timeout_milvus_ms,
            max_retries=settings.dep_max_retries,
            dep_name="milvus",
        )
    except FilterValidationError:
        raise
    except DependencyExhaustedError:
        log.exception("上下文检索依赖耗尽")
        return "上下文检索失败"
    except Exception:
        log.exception("上下文检索失败（已带安全过滤，不重试无过滤）")
        return "上下文检索失败"

    log.info(f'上下文检索结果：{res[0]}')

    context_pieces = []
    for hit in res[0]:
        context_pieces.append(f"{hit.get('context_text')}")
    set_span_attributes({
        "hit_count": len(context_pieces),
        "hit_preview": list(context_pieces),
    })
    score = await rag_evaluator.evaluate_context(query, context_pieces)
    log.info(f"上下文检索后，评估分数为: {score}")
    if score < 1.0:
        context_pieces = []

    return "\n".join(context_pieces) if context_pieces else "没有找到相关的历史上下文信息。"



class SearchInput(BaseModel):
    query: str = Field(description='需要搜索的内容或者关键词')
    user_name: str = Field(default="ZS", description='当前用户名（配额主体）')


@tool('my_search', args_schema=SearchInput, description='专门搜索互联网中的公开内容')
def my_search(query: str, user_name: str = "ZS") -> str:
    """搜索互联网上所有的公开内容"""
    settings = get_settings()
    if not settings.enable_web_search:
        return "联网搜索未启用（请设置 ENABLE_WEB_SEARCH=true 并配置 ZHIPU_API_KEY 后重启）"
    try:
        from utils.tool_sandbox import run_tool

        require_search_keys(settings)

        def _web_body():
            response = get_zhipu_client().web_search.web_search(
                search_engine="search_pro",
                search_query=query,
            )
            if response.search_result:
                return "\n\n".join([d.content for d in response.search_result])
            return "没有搜索到任何内容！"

        return run_tool(
            user_name or "ZS",
            "my_search",
            _web_body,
            egress_host=settings.egress_web_search_host,
        )
    except ConfigMissingError as e:
        return safe_error_message(e)
    except Exception as e:
        return safe_error_message(e, fallback="没有搜索到任何内容！")



# ----------------- 辅助函数 -----------------
# def pretty_print_messages(update, last_message=False):
#     is_subgraph = False
#     if isinstance(update, tuple):
#         ns, update = update
#         # skip parent graph updates in the printouts
#         if len(ns) == 0:
#             return
#
#         graph_id = ns[-1].split(":")[0]
#         print(f"Update from subgraph {graph_id}:")
#         print("\n")
#         is_subgraph = True
#
#     for node_name, node_update in update.items():
#         update_label = f"Update from node {node_name}:"
#         if is_subgraph:
#             update_label = "\t" + update_label
#
#         print(update_label)
#         print("\n")
#
#         if not node_update:
#             continue
#         if 'messages' not in node_update:
#             if isinstance(node_update, Sequence) and isinstance(node_update[-1], BaseMessage):
#                 pretty_print_message(node_update[-1])
#             else:
#                 print(node_update)
#             print("--------------\n")
#             continue
#         messages = convert_to_messages(node_update["messages"])
#         if last_message:
#             messages = messages[-1:]
#
#         for m in messages:
#             pretty_print_message(m, indent=is_subgraph)
#         print("\n")
#
#
# def pretty_print_message(message, indent=False):
#     pretty_message = message.pretty_repr(html=True)
#     if not indent:
#         print(pretty_message)
#         return
#
#     indented = "\n".join("\t" + c for c in pretty_message.split("\n"))
#     print(indented)

if __name__ == '__main__':
    # search_context.invoke()
    print(search_context("有界流和无界流的定义", 'text'))