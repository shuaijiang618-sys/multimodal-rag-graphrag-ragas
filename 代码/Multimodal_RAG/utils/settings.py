"""Central external configuration (Plan D1–D17)."""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent

_SENSITIVE_RE = re.compile(
    r"(?i)(api[_-]?key|password|authorization)\s*[:=]\s*['\"]?([^\s'\"]+)"
)


class ConfigMissingError(Exception):
    """Required configuration is missing or empty."""

    def __init__(self, category: str, names: list[str], message: str | None = None):
        self.category = category
        self.names = names
        detail = message or f"缺少{category}配置: {', '.join(names)}"
        super().__init__(detail)


class ConfigInvalidError(Exception):
    """Configuration value is present but invalid."""

    def __init__(self, category: str, names: list[str], message: str | None = None):
        self.category = category
        self.names = names
        detail = message or f"{category}配置无效: {', '.join(names)}"
        super().__init__(detail)


def _empty_to_none(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, str):
        s = v.strip()
        return s if s else None
    return v


def _parse_bool(v: Any, default: bool) -> bool:
    if v is None or v == "":
        return default
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in {"true", "1", "yes", "on"}:
        return True
    if s in {"false", "0", "no", "off"}:
        return False
    return default


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    llm_provider: str = Field(default="openai", alias="LLM_PROVIDER")
    openai_api_key: Optional[str] = Field(default=None, alias="OPENAI_API_KEY")
    openai_base_url: Optional[str] = Field(default=None, alias="OPENAI_BASE_URL")

    enable_multimodal: bool = Field(default=True, alias="ENABLE_MULTIMODAL")
    alibaba_api_key: Optional[str] = Field(default=None, alias="ALIBABA_API_KEY")
    alibaba_base_url: Optional[str] = Field(default=None, alias="ALIBABA_BASE_URL")

    enable_web_search: bool = Field(default=False, alias="ENABLE_WEB_SEARCH")
    zhipu_api_key: Optional[str] = Field(default=None, alias="ZHIPU_API_KEY")

    deepseek_api_key: Optional[str] = Field(default=None, alias="DEEPSEEK_API_KEY")
    deepseek_base_url: Optional[str] = Field(default=None, alias="DEEPSEEK_BASE_URL")
    k2_api_key: Optional[str] = Field(default=None, alias="K2_API_KEY")
    k2_base_url: Optional[str] = Field(default=None, alias="K2_BASE_URL")
    minimax_api_key: Optional[str] = Field(default=None, alias="MINIMAX_API_KEY")
    minimax_base_url: Optional[str] = Field(default=None, alias="MINIMAX_BASE_URL")
    local_base_url: Optional[str] = Field(default=None, alias="LOCAL_BASE_URL")

    milvus_uri: Optional[str] = Field(default=None, alias="MILVUS_URI")
    milvus_user: Optional[str] = Field(default=None, alias="MILVUS_USER")
    milvus_password: Optional[str] = Field(default=None, alias="MILVUS_PASSWORD")
    milvus_db_name: Optional[str] = Field(default=None, alias="MILVUS_DB_NAME")

    rag_output_dir: Optional[str] = Field(default=None, alias="RAG_OUTPUT_DIR")
    rag_images_dir: Optional[str] = Field(default=None, alias="RAG_IMAGES_DIR")
    rag_allowed_read_roots: Optional[str] = Field(default=None, alias="RAG_ALLOWED_READ_ROOTS")
    rag_upload_dir: Optional[str] = Field(default=None, alias="RAG_UPLOAD_DIR")

    enable_langfuse: bool = Field(default=False, alias="ENABLE_LANGFUSE")
    langfuse_public_key: Optional[str] = Field(default=None, alias="LANGFUSE_PUBLIC_KEY")
    langfuse_secret_key: Optional[str] = Field(default=None, alias="LANGFUSE_SECRET_KEY")
    langfuse_host: Optional[str] = Field(default="https://cloud.langfuse.com", alias="LANGFUSE_HOST")
    langfuse_timeout_ms: int = Field(default=2000, alias="LANGFUSE_TIMEOUT_MS")

    checkpoint_backend: str = Field(default="memory", alias="CHECKPOINT_BACKEND")
    checkpoint_postgres_uri: Optional[str] = Field(default=None, alias="CHECKPOINT_POSTGRES_URI")
    checkpoint_ttl_seconds: int = Field(default=604800, alias="CHECKPOINT_TTL_SECONDS")
    checkpoint_connect_timeout_ms: int = Field(default=3000, alias="CHECKPOINT_CONNECT_TIMEOUT_MS")

    intent_confidence_threshold: float = Field(default=0.65, alias="INTENT_CONFIDENCE_THRESHOLD")
    intent_timeout_ms: int = Field(default=5000, alias="INTENT_TIMEOUT_MS")

    ctx_window_turns: int = Field(default=10, alias="CTX_WINDOW_TURNS")
    ctx_summary_max_chars: int = Field(default=2000, alias="CTX_SUMMARY_MAX_CHARS")
    ctx_summary_timeout_ms: int = Field(default=8000, alias="CTX_SUMMARY_TIMEOUT_MS")
    ctx_memory_ttl_seconds: int = Field(default=2592000, alias="CTX_MEMORY_TTL_SECONDS")
    ctx_memory_min_score: float = Field(default=0.7, alias="CTX_MEMORY_MIN_SCORE")
    ctx_memory_write_without_score: bool = Field(default=False, alias="CTX_MEMORY_WRITE_WITHOUT_SCORE")

    rate_limit_global_concurrency: int = Field(default=8, alias="RATE_LIMIT_GLOBAL_CONCURRENCY")
    rate_limit_user_max: int = Field(default=10, alias="RATE_LIMIT_USER_MAX")
    rate_limit_user_window_seconds: int = Field(default=60, alias="RATE_LIMIT_USER_WINDOW_SECONDS")
    dep_timeout_llm_ms: int = Field(default=60000, alias="DEP_TIMEOUT_LLM_MS")
    dep_timeout_embed_ms: int = Field(default=30000, alias="DEP_TIMEOUT_EMBED_MS")
    dep_timeout_milvus_ms: int = Field(default=10000, alias="DEP_TIMEOUT_MILVUS_MS")
    dep_timeout_web_ms: int = Field(default=15000, alias="DEP_TIMEOUT_WEB_MS")
    dep_max_retries: int = Field(default=2, alias="DEP_MAX_RETRIES")
    dep_retry_backoff_ms: int = Field(default=200, alias="DEP_RETRY_BACKOFF_MS")

    egress_allowlist: str = Field(default="", alias="EGRESS_ALLOWLIST")
    egress_web_search_host: str = Field(default="open.bigmodel.cn", alias="EGRESS_WEB_SEARCH_HOST")
    tool_timeout_ms: int = Field(default=15000, alias="TOOL_TIMEOUT_MS")
    tool_quota_user_max: int = Field(default=20, alias="TOOL_QUOTA_USER_MAX")
    tool_quota_window_seconds: int = Field(default=60, alias="TOOL_QUOTA_WINDOW_SECONDS")
    tool_output_max_bytes: int = Field(default=65536, alias="TOOL_OUTPUT_MAX_BYTES")
    tool_global_concurrency: int = Field(default=4, alias="TOOL_GLOBAL_CONCURRENCY")

    ingest_max_running: int = Field(default=2, alias="INGEST_MAX_RUNNING")
    ingest_queue_max: int = Field(default=8, alias="INGEST_QUEUE_MAX")
    ingest_job_timeout_ms: int = Field(default=600000, alias="INGEST_JOB_TIMEOUT_MS")

    mw_tenant_required: bool = Field(default=True, alias="MW_TENANT_REQUIRED")
    mw_cache_enabled: bool = Field(default=True, alias="MW_CACHE_ENABLED")
    mw_cache_ttl_seconds: int = Field(default=60, alias="MW_CACHE_TTL_SECONDS")
    mw_audit_enabled: bool = Field(default=True, alias="MW_AUDIT_ENABLED")

    retr_rewrite_enabled: bool = Field(default=True, alias="RETR_REWRITE_ENABLED")
    retr_rerank_enabled: bool = Field(default=True, alias="RETR_RERANK_ENABLED")
    retr_top_k: int = Field(default=5, alias="RETR_TOP_K")
    golden_set_path: str = Field(default="eval/golden_set.json", alias="GOLDEN_SET_PATH")

    graphrag_enabled: bool = Field(default=False, alias="GRAPHRAG_ENABLED")

    @field_validator(
        "openai_api_key",
        "openai_base_url",
        "alibaba_api_key",
        "alibaba_base_url",
        "zhipu_api_key",
        "deepseek_api_key",
        "deepseek_base_url",
        "k2_api_key",
        "k2_base_url",
        "minimax_api_key",
        "minimax_base_url",
        "local_base_url",
        "milvus_uri",
        "milvus_user",
        "milvus_password",
        "milvus_db_name",
        "rag_output_dir",
        "rag_images_dir",
        "rag_allowed_read_roots",
        "rag_upload_dir",
        "langfuse_public_key",
        "langfuse_secret_key",
        "langfuse_host",
        "checkpoint_postgres_uri",
        mode="before",
    )
    @classmethod
    def strip_strings(cls, v: Any) -> Any:
        return _empty_to_none(v)

    @field_validator("enable_multimodal", mode="before")
    @classmethod
    def parse_enable_multimodal(cls, v: Any) -> bool:
        return _parse_bool(v, True)

    @field_validator("enable_web_search", mode="before")
    @classmethod
    def parse_enable_web_search(cls, v: Any) -> bool:
        return _parse_bool(v, False)

    @field_validator("enable_langfuse", mode="before")
    @classmethod
    def parse_enable_langfuse(cls, v: Any) -> bool:
        return _parse_bool(v, False)

    @field_validator("langfuse_timeout_ms", mode="before")
    @classmethod
    def parse_langfuse_timeout(cls, v: Any) -> int:
        if v is None or v == "":
            return 2000
        try:
            n = int(str(v).strip())
            return n if n > 0 else 2000
        except (TypeError, ValueError):
            return 2000

    @field_validator("langfuse_host", mode="before")
    @classmethod
    def default_langfuse_host(cls, v: Any) -> str:
        s = _empty_to_none(v)
        return s or "https://cloud.langfuse.com"

    @field_validator("checkpoint_backend", mode="before")
    @classmethod
    def parse_checkpoint_backend(cls, v: Any) -> str:
        if v is None or v == "":
            return "memory"
        s = str(v).strip().lower()
        if s in {"memory", "postgres"}:
            return s
        raise ConfigInvalidError(
            "Checkpointer",
            ["CHECKPOINT_BACKEND"],
            f"CHECKPOINT_BACKEND 配置无效: {v!r}（仅允许 memory|postgres）",
        )

    @field_validator("checkpoint_ttl_seconds", mode="before")
    @classmethod
    def parse_checkpoint_ttl(cls, v: Any) -> int:
        if v is None or v == "":
            return 604800
        try:
            n = int(str(v).strip())
            return n if n > 0 else 604800
        except (TypeError, ValueError):
            return 604800

    @field_validator("checkpoint_connect_timeout_ms", mode="before")
    @classmethod
    def parse_checkpoint_timeout(cls, v: Any) -> int:
        if v is None or v == "":
            return 3000
        try:
            n = int(str(v).strip())
            return n if n > 0 else 3000
        except (TypeError, ValueError):
            return 3000

    @field_validator("intent_confidence_threshold", mode="before")
    @classmethod
    def parse_intent_confidence_threshold(cls, v: Any) -> float:
        default = 0.65
        if v is None or v == "":
            return default
        try:
            n = float(str(v).strip())
            if 0.0 <= n <= 1.0:
                return n
        except (TypeError, ValueError):
            pass
        import logging

        logging.getLogger(__name__).warning(
            "[intent-config] INTENT_CONFIDENCE_THRESHOLD invalid %r, fallback %s",
            v,
            default,
        )
        return default

    @field_validator("intent_timeout_ms", mode="before")
    @classmethod
    def parse_intent_timeout_ms(cls, v: Any) -> int:
        default = 5000
        if v is None or v == "":
            return default
        try:
            n = int(str(v).strip())
            if n > 0:
                return n
        except (TypeError, ValueError):
            pass
        import logging

        logging.getLogger(__name__).warning(
            "[intent-config] INTENT_TIMEOUT_MS invalid %r, fallback %s",
            v,
            default,
        )
        return default

    @field_validator("ctx_window_turns", mode="before")
    @classmethod
    def parse_ctx_window_turns(cls, v: Any) -> int:
        default = 10
        if v is None or v == "":
            return default
        try:
            n = int(str(v).strip())
            if n > 0:
                return n
        except (TypeError, ValueError):
            pass
        import logging

        logging.getLogger(__name__).warning(
            "[ctx-config] CTX_WINDOW_TURNS invalid %r, fallback %s", v, default
        )
        return default

    @field_validator("ctx_summary_max_chars", mode="before")
    @classmethod
    def parse_ctx_summary_max_chars(cls, v: Any) -> int:
        default = 2000
        if v is None or v == "":
            return default
        try:
            n = int(str(v).strip())
            if n > 0:
                return n
        except (TypeError, ValueError):
            pass
        import logging

        logging.getLogger(__name__).warning(
            "[ctx-config] CTX_SUMMARY_MAX_CHARS invalid %r, fallback %s", v, default
        )
        return default

    @field_validator("ctx_summary_timeout_ms", mode="before")
    @classmethod
    def parse_ctx_summary_timeout_ms(cls, v: Any) -> int:
        default = 8000
        if v is None or v == "":
            return default
        try:
            n = int(str(v).strip())
            if n > 0:
                return n
        except (TypeError, ValueError):
            pass
        import logging

        logging.getLogger(__name__).warning(
            "[ctx-config] CTX_SUMMARY_TIMEOUT_MS invalid %r, fallback %s", v, default
        )
        return default

    @field_validator("ctx_memory_ttl_seconds", mode="before")
    @classmethod
    def parse_ctx_memory_ttl_seconds(cls, v: Any) -> int:
        default = 2592000
        if v is None or v == "":
            return default
        try:
            n = int(str(v).strip())
            if n > 0:
                return n
        except (TypeError, ValueError):
            pass
        import logging

        logging.getLogger(__name__).warning(
            "[ctx-config] CTX_MEMORY_TTL_SECONDS invalid %r, fallback %s", v, default
        )
        return default

    @field_validator("ctx_memory_min_score", mode="before")
    @classmethod
    def parse_ctx_memory_min_score(cls, v: Any) -> float:
        default = 0.7
        if v is None or v == "":
            return default
        try:
            n = float(str(v).strip())
            if 0.0 <= n <= 1.0:
                return n
        except (TypeError, ValueError):
            pass
        import logging

        logging.getLogger(__name__).warning(
            "[ctx-config] CTX_MEMORY_MIN_SCORE invalid %r, fallback %s", v, default
        )
        return default

    @field_validator("ctx_memory_write_without_score", mode="before")
    @classmethod
    def parse_ctx_memory_write_without_score(cls, v: Any) -> bool:
        return _parse_bool(v, False)

    @staticmethod
    def _parse_positive_int_with_rate_config(v: Any, default: int, name: str) -> int:
        if v is None or v == "":
            return default
        try:
            n = int(str(v).strip())
            if n > 0:
                return n
        except (TypeError, ValueError):
            pass
        import logging

        logging.getLogger(__name__).warning(
            "[rate-config] %s invalid %r, fallback %s", name, v, default
        )
        return default

    @field_validator("rate_limit_global_concurrency", mode="before")
    @classmethod
    def parse_rate_limit_global_concurrency(cls, v: Any) -> int:
        return cls._parse_positive_int_with_rate_config(v, 8, "RATE_LIMIT_GLOBAL_CONCURRENCY")

    @field_validator("rate_limit_user_max", mode="before")
    @classmethod
    def parse_rate_limit_user_max(cls, v: Any) -> int:
        return cls._parse_positive_int_with_rate_config(v, 10, "RATE_LIMIT_USER_MAX")

    @field_validator("rate_limit_user_window_seconds", mode="before")
    @classmethod
    def parse_rate_limit_user_window_seconds(cls, v: Any) -> int:
        return cls._parse_positive_int_with_rate_config(v, 60, "RATE_LIMIT_USER_WINDOW_SECONDS")

    @field_validator("dep_timeout_llm_ms", mode="before")
    @classmethod
    def parse_dep_timeout_llm_ms(cls, v: Any) -> int:
        return cls._parse_positive_int_with_rate_config(v, 60000, "DEP_TIMEOUT_LLM_MS")

    @field_validator("dep_timeout_embed_ms", mode="before")
    @classmethod
    def parse_dep_timeout_embed_ms(cls, v: Any) -> int:
        return cls._parse_positive_int_with_rate_config(v, 30000, "DEP_TIMEOUT_EMBED_MS")

    @field_validator("dep_timeout_milvus_ms", mode="before")
    @classmethod
    def parse_dep_timeout_milvus_ms(cls, v: Any) -> int:
        return cls._parse_positive_int_with_rate_config(v, 10000, "DEP_TIMEOUT_MILVUS_MS")

    @field_validator("dep_timeout_web_ms", mode="before")
    @classmethod
    def parse_dep_timeout_web_ms(cls, v: Any) -> int:
        return cls._parse_positive_int_with_rate_config(v, 15000, "DEP_TIMEOUT_WEB_MS")

    @field_validator("dep_retry_backoff_ms", mode="before")
    @classmethod
    def parse_dep_retry_backoff_ms(cls, v: Any) -> int:
        return cls._parse_positive_int_with_rate_config(v, 200, "DEP_RETRY_BACKOFF_MS")

    @field_validator("dep_max_retries", mode="before")
    @classmethod
    def parse_dep_max_retries(cls, v: Any) -> int:
        default = 2
        if v is None or v == "":
            return default
        try:
            n = int(str(v).strip())
            if n >= 0:
                return n
        except (TypeError, ValueError):
            pass
        import logging

        logging.getLogger(__name__).warning(
            "[rate-config] DEP_MAX_RETRIES invalid %r, fallback %s", v, default
        )
        return default

    @staticmethod
    def _parse_positive_int_with_egress_config(v: Any, default: int, name: str) -> int:
        if v is None or v == "":
            return default
        try:
            n = int(str(v).strip())
            if n > 0:
                return n
        except (TypeError, ValueError):
            pass
        import logging

        logging.getLogger(__name__).warning(
            "[egress-config] %s invalid %r, fallback %s", name, v, default
        )
        return default

    @field_validator("egress_allowlist", mode="before")
    @classmethod
    def parse_egress_allowlist(cls, v: Any) -> str:
        if v is None:
            return ""
        return str(v).strip()

    @field_validator("egress_web_search_host", mode="before")
    @classmethod
    def parse_egress_web_search_host(cls, v: Any) -> str:
        default = "open.bigmodel.cn"
        if v is None or str(v).strip() == "":
            return default
        return str(v).strip().lower()

    @field_validator("tool_timeout_ms", mode="before")
    @classmethod
    def parse_tool_timeout_ms(cls, v: Any) -> int:
        return cls._parse_positive_int_with_egress_config(v, 15000, "TOOL_TIMEOUT_MS")

    @field_validator("tool_quota_user_max", mode="before")
    @classmethod
    def parse_tool_quota_user_max(cls, v: Any) -> int:
        return cls._parse_positive_int_with_egress_config(v, 20, "TOOL_QUOTA_USER_MAX")

    @field_validator("tool_quota_window_seconds", mode="before")
    @classmethod
    def parse_tool_quota_window_seconds(cls, v: Any) -> int:
        return cls._parse_positive_int_with_egress_config(v, 60, "TOOL_QUOTA_WINDOW_SECONDS")

    @field_validator("tool_output_max_bytes", mode="before")
    @classmethod
    def parse_tool_output_max_bytes(cls, v: Any) -> int:
        return cls._parse_positive_int_with_egress_config(v, 65536, "TOOL_OUTPUT_MAX_BYTES")

    @field_validator("tool_global_concurrency", mode="before")
    @classmethod
    def parse_tool_global_concurrency(cls, v: Any) -> int:
        return cls._parse_positive_int_with_egress_config(v, 4, "TOOL_GLOBAL_CONCURRENCY")

    @staticmethod
    def _parse_positive_int_with_ingest_config(v: Any, default: int, name: str) -> int:
        if v is None or v == "":
            return default
        try:
            n = int(str(v).strip())
            if n > 0:
                return n
        except (TypeError, ValueError):
            pass
        import logging

        logging.getLogger(__name__).warning(
            "[ingest-config] %s invalid %r, fallback %s", name, v, default
        )
        return default

    @staticmethod
    def _parse_non_negative_int_with_ingest_config(v: Any, default: int, name: str) -> int:
        """Allow 0; reject negative / non-int."""
        if v is None or v == "":
            return default
        try:
            n = int(str(v).strip())
            if n >= 0:
                return n
        except (TypeError, ValueError):
            pass
        import logging

        logging.getLogger(__name__).warning(
            "[ingest-config] %s invalid %r, fallback %s", name, v, default
        )
        return default

    @field_validator("ingest_max_running", mode="before")
    @classmethod
    def parse_ingest_max_running(cls, v: Any) -> int:
        return cls._parse_positive_int_with_ingest_config(v, 2, "INGEST_MAX_RUNNING")

    @field_validator("ingest_queue_max", mode="before")
    @classmethod
    def parse_ingest_queue_max(cls, v: Any) -> int:
        return cls._parse_non_negative_int_with_ingest_config(v, 8, "INGEST_QUEUE_MAX")

    @field_validator("ingest_job_timeout_ms", mode="before")
    @classmethod
    def parse_ingest_job_timeout_ms(cls, v: Any) -> int:
        return cls._parse_positive_int_with_ingest_config(v, 600000, "INGEST_JOB_TIMEOUT_MS")

    @staticmethod
    def _parse_bool_with_mw_config(v: Any, default: bool, name: str) -> bool:
        if v is None or v == "":
            return default
        if isinstance(v, bool):
            return v
        s = str(v).strip().lower()
        if s in {"1", "true", "yes", "on"}:
            return True
        if s in {"0", "false", "no", "off"}:
            return False
        import logging

        logging.getLogger(__name__).warning(
            "[mw-config] %s invalid %r, fallback %s", name, v, default
        )
        return default

    @staticmethod
    def _parse_positive_int_with_mw_config(v: Any, default: int, name: str) -> int:
        if v is None or v == "":
            return default
        try:
            n = int(str(v).strip())
            if n > 0:
                return n
        except (TypeError, ValueError):
            pass
        import logging

        logging.getLogger(__name__).warning(
            "[mw-config] %s invalid %r, fallback %s", name, v, default
        )
        return default

    @field_validator("mw_tenant_required", mode="before")
    @classmethod
    def parse_mw_tenant_required(cls, v: Any) -> bool:
        return cls._parse_bool_with_mw_config(v, True, "MW_TENANT_REQUIRED")

    @field_validator("mw_cache_enabled", mode="before")
    @classmethod
    def parse_mw_cache_enabled(cls, v: Any) -> bool:
        return cls._parse_bool_with_mw_config(v, True, "MW_CACHE_ENABLED")

    @field_validator("mw_audit_enabled", mode="before")
    @classmethod
    def parse_mw_audit_enabled(cls, v: Any) -> bool:
        return cls._parse_bool_with_mw_config(v, True, "MW_AUDIT_ENABLED")

    @field_validator("mw_cache_ttl_seconds", mode="before")
    @classmethod
    def parse_mw_cache_ttl_seconds(cls, v: Any) -> int:
        return cls._parse_positive_int_with_mw_config(v, 60, "MW_CACHE_TTL_SECONDS")

    @staticmethod
    def _parse_bool_with_retr_config(v: Any, default: bool, name: str) -> bool:
        if v is None or v == "":
            return default
        if isinstance(v, bool):
            return v
        s = str(v).strip().lower()
        if s in {"1", "true", "yes", "on"}:
            return True
        if s in {"0", "false", "no", "off"}:
            return False
        import logging

        logging.getLogger(__name__).warning(
            "[retr-config] %s invalid %r, fallback %s", name, v, default
        )
        return default

    @staticmethod
    def _parse_positive_int_with_retr_config(v: Any, default: int, name: str) -> int:
        if v is None or v == "":
            return default
        try:
            n = int(str(v).strip())
            if n > 0:
                return n
        except (TypeError, ValueError):
            pass
        import logging

        logging.getLogger(__name__).warning(
            "[retr-config] %s invalid %r, fallback %s", name, v, default
        )
        return default

    @field_validator("retr_rewrite_enabled", mode="before")
    @classmethod
    def parse_retr_rewrite_enabled(cls, v: Any) -> bool:
        return cls._parse_bool_with_retr_config(v, True, "RETR_REWRITE_ENABLED")

    @field_validator("retr_rerank_enabled", mode="before")
    @classmethod
    def parse_retr_rerank_enabled(cls, v: Any) -> bool:
        return cls._parse_bool_with_retr_config(v, True, "RETR_RERANK_ENABLED")

    @field_validator("retr_top_k", mode="before")
    @classmethod
    def parse_retr_top_k(cls, v: Any) -> int:
        return cls._parse_positive_int_with_retr_config(v, 5, "RETR_TOP_K")

    @field_validator("golden_set_path", mode="before")
    @classmethod
    def parse_golden_set_path(cls, v: Any) -> str:
        default = "eval/golden_set.json"
        if v is None or str(v).strip() == "":
            if v is not None and str(v).strip() == "":
                import logging

                logging.getLogger(__name__).warning(
                    "[retr-config] GOLDEN_SET_PATH invalid %r, fallback %s", v, default
                )
            return default
        return str(v).strip()

    @staticmethod
    def _parse_bool_with_graph_config(v: Any, default: bool, name: str) -> bool:
        if v is None or v == "":
            return default
        if isinstance(v, bool):
            return v
        s = str(v).strip().lower()
        if s in {"1", "true", "yes", "on"}:
            return True
        if s in {"0", "false", "no", "off"}:
            return False
        import logging

        logging.getLogger(__name__).warning(
            "[graph-config] %s invalid %r, fallback %s", name, v, default
        )
        return default

    @field_validator("graphrag_enabled", mode="before")
    @classmethod
    def parse_graphrag_enabled(cls, v: Any) -> bool:
        return cls._parse_bool_with_graph_config(v, False, "GRAPHRAG_ENABLED")

    @field_validator("llm_provider", mode="before")
    @classmethod
    def default_provider(cls, v: Any) -> str:
        s = _empty_to_none(v)
        return (s or "openai").lower()

    def resolve_path(self, value: str | Path) -> Path:
        p = Path(value).expanduser()
        if p.is_absolute():
            return p
        return (PROJECT_ROOT / p).resolve()

    @property
    def rag_output_path(self) -> Path | None:
        if not self.rag_output_dir:
            return None
        return self.resolve_path(self.rag_output_dir)

    @property
    def rag_images_path(self) -> Path | None:
        if not self.rag_images_dir:
            return None
        return self.resolve_path(self.rag_images_dir)

    def allowed_read_root_paths(self) -> list[Path]:
        """OUTPUT → IMAGES → RAG_ALLOWED_READ_ROOTS (os.pathsep), resolved & deduped."""
        roots: list[Path] = []
        seen: set[Path] = set()

        def _add(p: Path | None) -> None:
            if p is None:
                return
            resolved = p.resolve()
            if resolved in seen:
                return
            seen.add(resolved)
            roots.append(resolved)

        _add(self.rag_output_path)
        _add(self.rag_images_path)
        if self.rag_allowed_read_roots:
            for part in self.rag_allowed_read_roots.split(os.pathsep):
                part = part.strip()
                if not part:
                    continue
                _add(self.resolve_path(part))
        return roots

    def upload_dir_path(self) -> Path | None:
        if self.rag_upload_dir:
            return self.resolve_path(self.rag_upload_dir)
        return self.rag_images_path


def safe_error_message(exc: BaseException, fallback: str = "操作失败") -> str:
    """User-facing message that never echoes secrets."""
    if isinstance(exc, (ConfigMissingError, ConfigInvalidError)):
        return str(exc)
    text = str(exc)
    lower = text.lower()
    has_secret = bool(_SENSITIVE_RE.search(text))
    if has_secret:
        text = _SENSITIVE_RE.sub(r"\1=[REDACTED]", text)
        lower = text.lower()
    if any(x in lower for x in ("unauthorized", "401", "403", "invalid api", "api_key=[redacted]")):
        return "上游认证失败"
    if "milvus" in lower or "connection refused" in lower or "connection error" in lower:
        return "向量库连接或认证失败"
    if has_secret:
        return fallback
    if len(text) > 300:
        return fallback
    return text or fallback


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    load_dotenv(PROJECT_ROOT / ".env", override=True)
    load_dotenv(override=True)
    return Settings()


def clear_settings_cache() -> None:
    get_settings.cache_clear()


def require_llm_keys(settings: Settings | None = None) -> Settings:
    s = settings or get_settings()
    provider = s.llm_provider
    missing: list[str] = []
    if provider == "openai":
        if not s.openai_api_key:
            missing.append("OPENAI_API_KEY")
        if not s.openai_base_url:
            missing.append("OPENAI_BASE_URL")
    elif provider == "deepseek":
        if not s.deepseek_api_key:
            missing.append("DEEPSEEK_API_KEY")
        if not s.deepseek_base_url:
            missing.append("DEEPSEEK_BASE_URL")
    elif provider in {"k2", "kimi"}:
        if not s.k2_api_key:
            missing.append("K2_API_KEY")
        if not s.k2_base_url:
            missing.append("K2_BASE_URL")
    else:
        raise ConfigInvalidError("密钥", ["LLM_PROVIDER"], f"不支持的 LLM_PROVIDER: {provider}")
    if missing:
        raise ConfigMissingError("密钥", missing)
    return s


def require_embedding_keys(settings: Settings | None = None) -> Settings:
    s = settings or get_settings()
    if not s.enable_multimodal:
        raise ConfigMissingError(
            "密钥",
            ["ENABLE_MULTIMODAL"],
            "建库/多模态能力需要 ENABLE_MULTIMODAL=true",
        )
    missing: list[str] = []
    if not s.alibaba_api_key:
        missing.append("ALIBABA_API_KEY")
    if not s.alibaba_base_url:
        missing.append("ALIBABA_BASE_URL")
    if missing:
        raise ConfigMissingError("密钥", missing)
    return s


def require_search_keys(settings: Settings | None = None) -> Settings:
    s = settings or get_settings()
    if not s.enable_web_search:
        raise ConfigMissingError(
            "密钥",
            ["ENABLE_WEB_SEARCH"],
            "联网搜索未启用（ENABLE_WEB_SEARCH!=true）",
        )
    if not s.zhipu_api_key:
        raise ConfigMissingError("密钥", ["ZHIPU_API_KEY"])
    return s


def require_milvus(settings: Settings | None = None) -> Settings:
    s = settings or get_settings()
    missing: list[str] = []
    if not s.milvus_uri:
        missing.append("MILVUS_URI")
    if not s.milvus_user:
        missing.append("MILVUS_USER")
    if not s.milvus_password:
        missing.append("MILVUS_PASSWORD")
    if missing:
        raise ConfigMissingError("向量库连接", missing)
    return s


def require_paths(settings: Settings | None = None) -> Settings:
    s = settings or get_settings()
    missing: list[str] = []
    if not s.rag_output_dir:
        missing.append("RAG_OUTPUT_DIR")
    if not s.rag_images_dir:
        missing.append("RAG_IMAGES_DIR")
    if missing:
        raise ConfigMissingError("路径", missing)
    return s
