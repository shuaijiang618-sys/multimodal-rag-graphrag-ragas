"""Explicit intent → graph node mapping (Plan D3/D4)."""

from __future__ import annotations

INTENT_ROUTE_TABLE: dict[str, str] = {
    "chitchat": "chitchat_node",
    "kb_qa": "first_chatbot",
    "image_search": "retriever_node",
    "clarify": "clarify_node",
    "refuse": "refuse_node",
    "web_fallback": "web_fallback",  # sentinel; expanded by route_by_intent (D12)
    "multi_hop": "graph_qa_node",
}
