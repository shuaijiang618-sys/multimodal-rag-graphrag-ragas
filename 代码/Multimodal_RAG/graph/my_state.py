from typing import Literal, Optional, List, Dict

from langgraph.graph import MessagesState


class MultiModalRAGState(MessagesState):
    """状态数据的结构类"""

    input_type: Literal["has_text", "only_image"]  # 用户输入类型
    context_retrieved: Optional[List[Dict[str, str]]]  # 从向量数据库中检索到的文本内容
    images_retrieved: Optional[List[str]]  # 从向量数据库中检索到的图片路径

    needs_retrieval: Optional[bool] =  False  # 是否需要检索
    evaluate_score: Optional[float]  # 评估分数
    final_response: Optional[str]  # 最终回答

    input_image: Optional[str] # 用户输入的图片，里面是base64编码的图片
    input_text: Optional[str]  # 用户输入的文本
    user: str = "ZS"

    human_answer: Optional[str] = 'rejected' # 用户是否同意RAG给的最终回答

    intent: Optional[str] = None
    intent_confidence: Optional[float] = None
    intent_slots: Optional[Dict] = None
    intent_routed: Optional[str] = None

    session_summary: Optional[str] = None
    ctx_budget_applied: Optional[bool] = None
    skip_long_term_memory: Optional[bool] = None

    graph_answer: Optional[str] = None
    graph_evidence: Optional[list] = None
    citations: Optional[list] = None
    graph_degraded: Optional[bool] = False


# 自定义异常类
class InvalidInputError(Exception):
    """自定义异常，用于表示无效输入"""
    def __init__(self, message: str, error_code: int = 400):
        self.message = message
        self.error_code = error_code
        super().__init__(self.message)