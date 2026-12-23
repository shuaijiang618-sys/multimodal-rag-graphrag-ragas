"""Graph QA nodes (Plan D12/D14): graph_qa_node + graph_answer_node."""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import AIMessage

from utils.citations import (
    citation_to_dict,
    citations_from_graph_evidence,
)
from utils.graph_qa import get_graph_qa

log = logging.getLogger(__name__)


def graph_qa_node(state: dict) -> dict[str, Any]:
    question = state.get("input_text") or ""
    try:
        result = get_graph_qa().ask(question)
        citations = [
            citation_to_dict(c)
            for c in citations_from_graph_evidence(result.evidence)
        ]
        evidence = [
            {"id_or_key": e.id_or_key, "snippet": e.snippet}
            for e in (result.evidence or [])
        ]
        return {
            "graph_answer": result.answer,
            "graph_evidence": evidence,
            "citations": citations,
            "graph_degraded": False,
        }
    except Exception:
        log.warning("[graph-degraded] reason=ask_failed")
        return {"graph_degraded": True}


def graph_answer_node(state: dict) -> dict[str, Any]:
    answer = state.get("graph_answer") or ""
    citations = list(state.get("citations") or [])
    context_retrieved = [
        {
            "text": str(c.get("snippet") or ""),
            "filename": str(c.get("id_or_key") or ""),
            "category": "graph",
        }
        for c in citations
    ]
    return {
        "messages": [AIMessage(content=answer)],
        "final_response": answer,
        "citations": citations,
        "context_retrieved": context_retrieved,
    }


def route_after_graph_qa(state: dict) -> str:
    if state.get("graph_degraded"):
        return "first_chatbot"
    return "graph_answer_node"
