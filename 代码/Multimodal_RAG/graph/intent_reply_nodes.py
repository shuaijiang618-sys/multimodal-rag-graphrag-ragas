"""Short-path reply nodes without retrieval (Plan D13/D24–D26)."""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage

CHITCHAT_TEXT = "您好！我在这儿，有什么可以帮您的吗？"
REFUSE_TEXT = "很抱歉，该请求无法处理或不予执行。"
WEB_DISABLED_TEXT = "联网未启用。当前无法使用网络搜索，请开启联网或改用知识库提问。"


def chitchat_node(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "messages": [AIMessage(content=CHITCHAT_TEXT)],
        "final_response": CHITCHAT_TEXT,
        "skip_long_term_memory": True,
    }


def clarify_node(state: dict[str, Any]) -> dict[str, Any]:
    slots = state.get("intent_slots") or {}
    missing = slots.get("missing") or slots.get("need")
    if missing:
        text = f"为了更好地回答您，请补充：{missing}？"
    else:
        text = "抱歉，我不太确定您的具体需求，能否再详细说明一下？"
    if not text.endswith("？"):
        text = text.rstrip("?？") + "？"
    return {
        "messages": [AIMessage(content=text)],
        "final_response": text,
        "skip_long_term_memory": True,
    }


def refuse_node(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "messages": [AIMessage(content=REFUSE_TEXT)],
        "final_response": REFUSE_TEXT,
        "skip_long_term_memory": True,
    }


def web_disabled_node(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "messages": [AIMessage(content=WEB_DISABLED_TEXT)],
        "final_response": WEB_DISABLED_TEXT,
        "skip_long_term_memory": True,
    }
