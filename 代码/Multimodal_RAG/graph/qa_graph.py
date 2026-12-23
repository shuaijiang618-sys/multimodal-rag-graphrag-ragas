"""Authoritative QA graph (Plan D12): build_qa_graph + get_qa_graph singleton."""

from __future__ import annotations

from typing import Any, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableConfig
from langgraph.constants import END, START
from langgraph.graph import StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.store.memory import InMemoryStore

from graph.all_router import (
    route_by_intent,
    route_evaluate_node,
    route_human_approval_node,
    route_human_node,
    route_llm_or_retriever,
)
from graph.evaluate_node import evaluate_answer
from graph.graph_qa_node import graph_answer_node, graph_qa_node, route_after_graph_qa
from graph.intent_node import intent_node
from graph.intent_reply_nodes import (
    chitchat_node,
    clarify_node,
    refuse_node,
    web_disabled_node,
)
from graph.my_state import InvalidInputError, MultiModalRAGState
from graph.prepare_context_node import prepare_context_node
from graph.search_node import SearchContextToolNode, retriever_node
from my_llm import invoke_llm_resilient
from utils.capability_registry import llm_registry, tool_registry
from utils.checkpointer_factory import get_checkpointer
from utils.langfuse_tracing import wrap_node
from utils.log_utils import log

_INTERRUPT_BEFORE = ["human_approval"]
_qa_graph_singleton: Optional[Any] = None


def _tools():
    return [tool_registry.resolve("tool.search_context")]


def _web_tools():
    return [tool_registry.resolve("tool.web_search")]


def process_input(state: MultiModalRAGState, config: RunnableConfig):
    """处理用户输入"""
    user_name = config["configurable"].get("user_name", "ZS")
    last_message = state["messages"][-1]
    log.info(f"用户 {user_name} 输入：{last_message}")
    input_type = "has_text"
    text_content = None
    image_url = None
    if isinstance(last_message, HumanMessage):
        if isinstance(last_message.content, list):
            content = last_message.content
            for item in content:
                if item.get("type") == "text":
                    text_content = item.get("text", None)
                elif item.get("type") == "image_url":
                    url = item.get("image_url", "").get("url")
                    if url:
                        image_url = url
    else:
        raise InvalidInputError(f"用户输入的消息错误！原始输入：{last_message}")

    if not text_content and image_url:
        input_type = "only_image"

    return {
        "input_type": input_type,
        "user": user_name,
        "input_text": text_content,
        "input_image": image_url,
    }


def first_chatbot(state: MultiModalRAGState):
    tools = _tools()
    llm_with_tools = llm_registry.resolve("llm.multimodal").bind_tools(tools)
    system_message = SystemMessage(
        content="""你是一名专精于 Apache Flink 的AI助手。你当前处于知识问答路径。

    # 核心指令：
    1.  若需要事实依据，可使用 `search_context` 工具检索知识库后再回答。
    2.  回答应优先基于工具返回的知识库内容；工具未找到相关信息时，回复：“关于这个问题，我当前的知识库中没有找到确切的资料。”
    3.  不要编造与知识库无关的 Flink 技术细节。
    """
    )
    return {
        "messages": [
            invoke_llm_resilient(llm_with_tools, [*state["messages"], system_message])
        ]
    }


def second_chatbot(state: MultiModalRAGState):
    return {
        "messages": [
            invoke_llm_resilient(llm_registry.resolve("llm.multimodal"), state["messages"])
        ]
    }


def third_chatbot(state: MultiModalRAGState):
    """处理多模态请求并返回Markdown格式的结果"""
    context_retrieved = state.get("context_retrieved")
    images = state.get("images_retrieved")

    count = 0
    context_pieces = []
    for hit in context_retrieved:
        count += 1
        context_pieces.append(
            f"检索后的内容{count}：\n {hit.get('text')} \n 资料来源：{hit.get('filename')}"
        )

    context = "\n\n".join(context_pieces) if context_pieces else "没有检索到相关的上下文信息。"

    input_text = state.get("input_text")
    input_image = state.get("input_image")

    system_prompt = f"""
        请根据用户输入和以下检索到的上下文内容生成响应，如果上下文内容中没有相关答案，请直接说明，不要自己直接输出答案。
        要求：
        1. 响应必须使用Markdown格式
        2. 在响应文字下方显示所有相关图片，图片的路径列表为{images}，使用Markdown图片语法：
        3. 在相关图片下面的最后一行显示上下文引用来源（来源文件名）
        4. 如果用户还输入了图片，请也结合上下文内容，生成文本响应内容。
        5. 如果用户还输入了文本，请结合上下文内容，生成文本响应内容。

        上下文内容：
        {context}
        """

    user_content = []
    if input_text:
        user_content.append({"type": "text", "text": input_text})
    if input_image:
        user_content.append({"type": "image_url", "image_url": {"url": input_image}})
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", system_prompt),
            ("user", user_content),
        ]
    )

    chain = prompt | llm_registry.resolve("llm.multimodal")
    return {"messages": [invoke_llm_resilient(chain, {"context": context})]}


def human_approval(state: MultiModalRAGState):
    from utils.langfuse_tracing import record_human_feedback

    log.info("已经进入了人工审批节点")
    log.info(f'当前的状态中的人工审批信息：{state["human_answer"]}')
    record_human_feedback(str(state.get("human_answer") or ""))


def fourth_chatbot(state: MultiModalRAGState):
    """网络搜索工具绑定的大模型，第四大模型调用"""
    web_tools = _web_tools()
    llm_tools = llm_registry.resolve("llm.multimodal").bind_tools(web_tools)
    input_text = state.get("input_text")
    system_message = SystemMessage(
        content="你是一个智能体助手，一定要优先调用互联网搜索工具，请根据用户输入和互联网搜索结果，生成回复。"
    )
    message = HumanMessage(
        content=[
            {"type": "text", "text": input_text},
        ],
    )
    return {"messages": [invoke_llm_resilient(llm_tools, [system_message, message])]}


def build_qa_graph():
    """Pure build of the authoritative CompiledGraph (Plan D12)."""
    tools = _tools()
    web_tools = _web_tools()
    checkpointer = get_checkpointer()
    store = InMemoryStore()

    builder = StateGraph(MultiModalRAGState)

    builder.add_node("process_input", wrap_node("process_input", process_input))
    builder.add_node("prepare_context", wrap_node("prepare_context", prepare_context_node))
    builder.add_node("intent_node", wrap_node("intent_node", intent_node))
    builder.add_node("chitchat_node", wrap_node("chitchat_node", chitchat_node))
    builder.add_node("clarify_node", wrap_node("clarify_node", clarify_node))
    builder.add_node("refuse_node", wrap_node("refuse_node", refuse_node))
    builder.add_node("web_disabled_node", wrap_node("web_disabled_node", web_disabled_node))

    builder.add_node("first_chatbot", wrap_node("first_chatbot", first_chatbot))

    search_context_node = SearchContextToolNode(tools=tools)
    builder.add_node("search_context", wrap_node("search_context", search_context_node))
    builder.add_node("retriever_node", wrap_node("retriever_node", retriever_node))
    builder.add_node("graph_qa_node", wrap_node("graph_qa_node", graph_qa_node))
    builder.add_node("graph_answer_node", wrap_node("graph_answer_node", graph_answer_node))
    builder.add_node("second_chatbot", wrap_node("second_chatbot", second_chatbot))
    builder.add_node("third_chatbot", wrap_node("third_chatbot", third_chatbot))
    builder.add_node("evaluate_node", wrap_node("evaluate_node", evaluate_answer))
    builder.add_node("human_approval", human_approval)
    builder.add_node("fourth_chatbot", wrap_node("fourth_chatbot", fourth_chatbot))
    builder.add_node("web_search_node", wrap_node("web_search_node", ToolNode(tools=web_tools)))

    builder.add_edge(START, "process_input")
    builder.add_edge("process_input", "prepare_context")
    builder.add_edge("prepare_context", "intent_node")
    builder.add_conditional_edges(
        "intent_node",
        route_by_intent,
        {
            "chitchat_node": "chitchat_node",
            "clarify_node": "clarify_node",
            "refuse_node": "refuse_node",
            "web_disabled_node": "web_disabled_node",
            "first_chatbot": "first_chatbot",
            "retriever_node": "retriever_node",
            "graph_qa_node": "graph_qa_node",
            "fourth_chatbot": "fourth_chatbot",
        },
    )
    builder.add_edge("chitchat_node", END)
    builder.add_edge("clarify_node", END)
    builder.add_edge("refuse_node", END)
    builder.add_edge("web_disabled_node", END)

    builder.add_conditional_edges(
        "first_chatbot", tools_condition, {"tools": "search_context", END: END}
    )

    builder.add_conditional_edges(
        "search_context",
        route_llm_or_retriever,
        {"retriever_node": "retriever_node", "second_chatbot": "second_chatbot"},
    )

    builder.add_edge("retriever_node", "third_chatbot")

    builder.add_conditional_edges(
        "graph_qa_node",
        route_after_graph_qa,
        {"first_chatbot": "first_chatbot", "graph_answer_node": "graph_answer_node"},
    )
    builder.add_conditional_edges(
        "graph_answer_node",
        route_evaluate_node,
        {"evaluate_node": "evaluate_node", END: END},
    )

    builder.add_conditional_edges(
        "third_chatbot", route_evaluate_node, {"evaluate_node": "evaluate_node", END: END}
    )
    builder.add_conditional_edges(
        "evaluate_node", route_human_node, {"human_approval": "human_approval", END: END}
    )
    builder.add_conditional_edges(
        "human_approval",
        route_human_approval_node,
        {"fourth_chatbot": "fourth_chatbot", END: END},
    )
    builder.add_conditional_edges(
        "fourth_chatbot",
        tools_condition,
        {"tools": "web_search_node", END: END},
    )
    builder.add_edge("web_search_node", "fourth_chatbot")

    return builder.compile(
        checkpointer=checkpointer,
        store=store,
        interrupt_before=list(_INTERRUPT_BEFORE),
    )


def get_qa_graph():
    """Process-wide lazy singleton CompiledGraph (Plan D12/D15)."""
    global _qa_graph_singleton
    if _qa_graph_singleton is None:
        _qa_graph_singleton = build_qa_graph()
    return _qa_graph_singleton


def reset_qa_graph_for_tests() -> None:
    global _qa_graph_singleton
    _qa_graph_singleton = None
