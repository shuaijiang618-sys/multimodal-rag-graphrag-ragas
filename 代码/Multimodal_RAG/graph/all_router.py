import logging

from langgraph.constants import END

from graph.intent_route_table import INTENT_ROUTE_TABLE
from graph.my_state import MultiModalRAGState
from utils.graph_qa import get_graph_qa
from utils.settings import get_settings

log = logging.getLogger(__name__)


def normalize_intent(intent: str) -> str:
    """multi_hop kept only when GRAPHRAG on + ready; else → kb_qa. ops_ingest→refuse."""
    if intent is None:
        return "clarify"
    key = str(intent).strip()
    if key == "multi_hop":
        settings = get_settings()
        if settings.graphrag_enabled and get_graph_qa().is_ready():
            return "multi_hop"
        return "kb_qa"
    if key == "ops_ingest":
        return "refuse"
    if key in INTENT_ROUTE_TABLE:
        return key
    return "clarify"


def resolve_routed_intent(intent: str, confidence: float, threshold: float) -> str:
    """Normalize then confidence gate (< → clarify)."""
    routed = normalize_intent(intent)
    try:
        conf = float(confidence)
    except (TypeError, ValueError):
        conf = 0.0
    if conf < float(threshold):
        return "clarify"
    return routed


def route_by_intent(state: MultiModalRAGState) -> str:
    """Return next node name only; does not write intent_routed (D6/D15)."""
    settings = get_settings()
    threshold = settings.intent_confidence_threshold
    intent = state.get("intent") or ""
    confidence = state.get("intent_confidence")
    if confidence is None:
        confidence = 0.0
    raw = str(intent).strip()
    routed = resolve_routed_intent(intent, confidence, threshold)
    if (
        raw == "multi_hop"
        and settings.graphrag_enabled
        and routed == "kb_qa"
        and not get_graph_qa().is_ready()
    ):
        log.warning("[graph-degraded] reason=not_ready")
    if routed == "web_fallback":
        if settings.enable_web_search:
            return "fourth_chatbot"
        return "web_disabled_node"
    return INTENT_ROUTE_TABLE[routed]


def route_only_image(state: MultiModalRAGState):
    """
    动态路由函数，如果用户仅仅输入图片，则进入LLM节点，否则进入知识库检索节点
    """

    if state.get('input_type') == 'only_image':
        return "retriever_node"
    return 'first_chatbot'

def route_llm_or_retriever(state: MultiModalRAGState):
    """
    动态路由函数，如果上下文检索到结果，则进入LLM节点，否则进入知识库检索节点
    """
    if messages := state.get("messages", []):
        tool_message = messages[-1]
    else:
        raise ValueError("No message found in input")

    if not tool_message.content or tool_message.content == "没有找到相关的历史上下文信息。":
        return "retriever_node"
    return 'second_chatbot'



def route_evaluate_node(state: MultiModalRAGState):
    """
    动态路由函数，如果用户仅仅输入图片，则不进行评估（目前RAGAS还不支持多模态评估），其他情况下进入评估节点
    """

    if state.get('input_type') == 'only_image':
        return END
    return 'evaluate_node'

def route_human_node(state: MultiModalRAGState):
    """
    动态路由函数，如果评估后的分值低于0.7，则进入人工介入节点
    """

    if state.get('evaluate_score') >= 0.7:
        return END
    return 'human_approval'


def route_human_approval_node(state: MultiModalRAGState):
    """
    动态路由函数，如果用户输入的是：approve 则结束，否则进入网络搜索
    """

    if state.get('human_answer') == 'approve':
        return END
    return 'fourth_chatbot'

