"""Lazy LLM / embedding / search clients (Plan D8)."""

from __future__ import annotations

from typing import Any, Optional

from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from utils.settings import (
    ConfigMissingError,
    get_settings,
    require_embedding_keys,
    require_llm_keys,
    require_search_keys,
)

_llm: Optional[Any] = None
_multimodal_llm: Optional[Any] = None
_embedding: Optional[Any] = None
_zhipu_client: Optional[Any] = None


def get_llm():
    global _llm
    if _llm is None:
        s = require_llm_keys()
        if s.llm_provider == "openai":
            _llm = ChatOpenAI(
                model="gpt-4o",
                temperature=0.6,
                api_key=s.openai_api_key,
                base_url=s.openai_base_url,
            )
        elif s.llm_provider == "deepseek":
            _llm = ChatOpenAI(
                model="deepseek-chat",
                temperature=0.6,
                api_key=s.deepseek_api_key,
                base_url=s.deepseek_base_url,
            )
        elif s.llm_provider in {"k2", "kimi"}:
            _llm = ChatOpenAI(
                model="kimi-k2-0711-preview",
                temperature=0.6,
                api_key=s.k2_api_key,
                base_url=s.k2_base_url,
            )
        else:
            raise ConfigMissingError("密钥", ["LLM_PROVIDER"], f"不支持的 LLM_PROVIDER: {s.llm_provider}")
    return _llm


def get_multimodal_llm():
    global _multimodal_llm
    if _multimodal_llm is None:
        s = get_settings()
        if not s.enable_multimodal:
            raise ConfigMissingError(
                "密钥",
                ["ENABLE_MULTIMODAL"],
                "多模态未启用（ENABLE_MULTIMODAL!=true）",
            )
        require_embedding_keys(s)
        _multimodal_llm = ChatOpenAI(
            model="qwen3-vl-plus",
            api_key=s.alibaba_api_key,
            base_url=s.alibaba_base_url,
        )
    return _multimodal_llm


def get_embedding():
    global _embedding
    if _embedding is None:
        s = get_settings()
        if not s.enable_multimodal:
            raise ConfigMissingError(
                "密钥",
                ["ENABLE_MULTIMODAL"],
                "嵌入/多模态未启用（ENABLE_MULTIMODAL!=true）",
            )
        require_embedding_keys(s)
        _embedding = OpenAIEmbeddings(
            api_key=s.alibaba_api_key,
            base_url=s.alibaba_base_url,
            model="text-embedding-v4",
            dimensions=1024,
            check_embedding_ctx_length=False,
        )
    return _embedding


def get_zhipu_client():
    global _zhipu_client
    if _zhipu_client is None:
        from zhipuai import ZhipuAI

        s = require_search_keys()
        _zhipu_client = ZhipuAI(api_key=s.zhipu_api_key)
    return _zhipu_client


def invoke_llm_resilient(llm: Any, messages: Any, **kwargs: Any) -> Any:
    """Production LLM invoke with timeout + bounded retries (Plan D17)."""
    import logging

    from utils.langfuse_tracing import extract_token_usage, set_span_attributes
    from utils.resilient_call import resilient_call
    from utils.settings import safe_error_message

    s = get_settings()
    result = resilient_call(
        lambda: llm.invoke(messages, **kwargs),
        timeout_ms=s.dep_timeout_llm_ms,
        max_retries=s.dep_max_retries,
        dep_name="llm",
    )
    try:
        usage = extract_token_usage(result)
        if usage is not None:
            tin, tout = usage
            set_span_attributes({"tokens_in": tin, "tokens_out": tout})
    except Exception as e:
        logging.getLogger(__name__).warning(
            "[langfuse-degraded] usage extract failed: %s", safe_error_message(e)
        )
    return result


def reset_llm_clients() -> None:
    """Test helper."""
    global _llm, _multimodal_llm, _embedding, _zhipu_client
    _llm = _multimodal_llm = _embedding = _zhipu_client = None


def __getattr__(name: str):
    """Transitional aliases; prefer get_* factories."""
    if name == "llm":
        return get_llm()
    if name == "multiModal_llm":
        return get_multimodal_llm()
    if name == "embedding":
        return get_embedding()
    if name == "zhipuai_client":
        return get_zhipu_client()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
