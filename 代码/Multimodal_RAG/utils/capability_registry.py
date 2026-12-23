"""Capability Registry: LLM / Tool / Retriever by logical ID (Plan D2–D8, D21)."""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, Optional

log = logging.getLogger(__name__)

Factory = Callable[[], Any]


class RegistryLookupError(Exception):
    def __init__(self, kind: str, logical_id: str, message: Optional[str] = None):
        self.kind = kind
        self.logical_id = logical_id
        super().__init__(message or f"unknown registry id kind={kind} id={logical_id}")


class RegistryDuplicateError(Exception):
    def __init__(self, kind: str, logical_id: str, message: Optional[str] = None):
        self.kind = kind
        self.logical_id = logical_id
        super().__init__(message or f"duplicate registry id kind={kind} id={logical_id}")


def normalize_id(logical_id: str) -> str:
    if logical_id is None:
        raise RegistryLookupError("?", "", "empty logical id")
    nid = str(logical_id).strip().lower()
    if not nid:
        raise RegistryLookupError("?", "", "empty logical id")
    return nid


class RegistryStore:
    def __init__(self, kind: str) -> None:
        self.kind = kind
        self._factories: Dict[str, Factory] = {}

    def register(self, logical_id: str, factory: Factory) -> None:
        nid = normalize_id(logical_id)
        if nid in self._factories:
            log.warning("[registry] result=duplicate_id kind=%s id=%s", self.kind, nid)
            raise RegistryDuplicateError(self.kind, nid)
        self._factories[nid] = factory

    def unregister(self, logical_id: str) -> None:
        nid = normalize_id(logical_id)
        self._factories.pop(nid, None)

    def reset_for_tests(self) -> None:
        self._factories.clear()

    def resolve(self, logical_id: str) -> Any:
        ensure_defaults()
        nid = normalize_id(logical_id)
        factory = self._factories.get(nid)
        if factory is None:
            log.warning("[registry] result=unknown_id kind=%s id=%s", self.kind, nid)
            raise RegistryLookupError(self.kind, nid)
        try:
            return factory()
        except Exception:
            log.warning(
                "[registry] result=resolve_failed kind=%s id=%s",
                self.kind,
                nid,
            )
            raise

    def has(self, logical_id: str) -> bool:
        try:
            nid = normalize_id(logical_id)
        except RegistryLookupError:
            return False
        return nid in self._factories


llm_registry = RegistryStore("llm")
tool_registry = RegistryStore("tool")
retriever_registry = RegistryStore("retriever")

_defaults_ready = False


def _register_if_absent(store: RegistryStore, logical_id: str, factory: Factory) -> None:
    if not store.has(logical_id):
        store.register(logical_id, factory)


def ensure_defaults() -> None:
    """Lazy-register default factories (Plan D8). Fill-missing so test inject wins (AC-I1)."""
    global _defaults_ready
    if _defaults_ready:
        return

    def _llm_text():
        from my_llm import get_llm

        return get_llm()

    def _llm_mm():
        from my_llm import get_multimodal_llm

        return get_multimodal_llm()

    def _tool_ctx():
        from graph.tools import search_context

        return search_context

    def _tool_web():
        from graph.tools import my_search

        return my_search

    def _retriever_kb():
        from milvus_db.collections_operator import COLLECTION_NAME, get_milvus_client
        from milvus_db.db_retriever import MilvusRetriever

        return MilvusRetriever(COLLECTION_NAME, get_milvus_client())

    _register_if_absent(llm_registry, "llm.text", _llm_text)
    _register_if_absent(llm_registry, "llm.multimodal", _llm_mm)
    _register_if_absent(tool_registry, "tool.search_context", _tool_ctx)
    _register_if_absent(tool_registry, "tool.web_search", _tool_web)
    _register_if_absent(retriever_registry, "retriever.kb_default", _retriever_kb)
    _defaults_ready = True


def reset_all_for_tests() -> None:
    global _defaults_ready
    llm_registry.reset_for_tests()
    tool_registry.reset_for_tests()
    retriever_registry.reset_for_tests()
    _defaults_ready = False
