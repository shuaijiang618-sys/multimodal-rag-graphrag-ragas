from langchain_core.messages import AIMessage
from ragas.embeddings import LangchainEmbeddingsWrapper
from ragas.llms import LangchainLLMWrapper
from evaluate.evaluate_self import RAGEvaluator
from graph.my_state import MultiModalRAGState
from my_llm import get_embedding
from utils.capability_registry import llm_registry
from utils.langfuse_tracing import set_span_attributes
from utils.log_utils import log

_rag_evaluator = None


def get_rag_evaluator() -> RAGEvaluator:
    global _rag_evaluator
    if _rag_evaluator is None:
        evaluator_llm = LangchainLLMWrapper(llm_registry.resolve("llm.text"))
        evaluator_embeddings = LangchainEmbeddingsWrapper(get_embedding())
        _rag_evaluator = RAGEvaluator(evaluator_llm, evaluator_embeddings)
    return _rag_evaluator


class _EvaluatorProxy:
    def __getattr__(self, item):
        return getattr(get_rag_evaluator(), item)

    async def evaluate_context(self, *args, **kwargs):
        return await get_rag_evaluator().evaluate_context(*args, **kwargs)

    async def evaluate_answer(self, *args, **kwargs):
        return await get_rag_evaluator().evaluate_answer(*args, **kwargs)


rag_evaluator = _EvaluatorProxy()


async def evaluate_answer(state: MultiModalRAGState):
    """评估大模型的响应和用户输入之间的相关性"""
    context_retrieved = state.get("context_retrieved")
    input_text = state.get("input_text")
    last_message = state["messages"][-1]
    answer = last_message.content if isinstance(last_message, AIMessage) else ""
    score = await get_rag_evaluator().evaluate_answer(input_text, context_retrieved, answer)
    log.info(f"RAG Evaluation Score: {score}")
    score_f = float(score)
    set_span_attributes(
        {
            "evaluation_score": score_f,
            "quality_below_threshold": score_f < 0.7,
        }
    )
    return {"evaluate_score": score_f}
