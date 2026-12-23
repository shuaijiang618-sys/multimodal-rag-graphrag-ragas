"""QA middleware chain: tenant → audit → rate → cache → runner (Plan D15–D16)."""

from __future__ import annotations

import uuid
from typing import Any, Awaitable, Callable, TypeVar

from utils.admission_control import (
    OVERLOAD_USER_MESSAGE,
    AdmissionTicket,
    RateLimitedError,
    get_admission_controller,
)
from utils.qa_audit import emit
from utils.qa_cache import get_qa_cache
from utils.resilient_call import DependencyExhaustedError, DependencyTimeoutError
from utils.settings import get_settings
from utils.tenant_context import (
    MSG_TENANT_REJECTED,
    TenantRejectedError,
    reset_request_context,
    set_request_context,
    validate_tenant_id,
)

T = TypeVar("T")

DEP_UNAVAILABLE_USER_MESSAGE = "依赖服务暂时不可用，请稍后再试。"

# Fixed messages that must not be cached
_NON_CACHEABLE = frozenset(
    {
        MSG_TENANT_REJECTED,
        OVERLOAD_USER_MESSAGE,
        DEP_UNAVAILABLE_USER_MESSAGE,
    }
)


def _admit_or_reject(user_id: str) -> AdmissionTicket | str:
    controller = get_admission_controller()
    try:
        return controller.try_enter(user_id)
    except RateLimitedError as e:
        return e.user_message or OVERLOAD_USER_MESSAGE


def _is_cacheable_success(result: Any) -> bool:
    if not isinstance(result, str):
        return False
    if not result.strip():
        return False
    if result in _NON_CACHEABLE:
        return False
    if result.startswith("缺少租户"):
        return False
    return True


def _end_result_label(result: Any) -> str:
    if isinstance(result, str):
        if result == MSG_TENANT_REJECTED or result.startswith("缺少租户"):
            return "tenant_rejected"
        if result == OVERLOAD_USER_MESSAGE:
            return "rate_limited"
        if result == DEP_UNAVAILABLE_USER_MESSAGE:
            return "dep_unavailable"
    return "ok"


def run_qa_middleware_sync(
    user_id: str,
    runner: Callable[[], T],
    *,
    tenant_id: str | None,
    query: str = "",
    modality: str = "text",
) -> T | str:
    s = get_settings()
    request_id = uuid.uuid4().hex
    tokens = set_request_context(tenant_id, request_id)
    ticket = None
    try:
        if s.mw_tenant_required:
            try:
                tenant_id = validate_tenant_id(tenant_id)
            except TenantRejectedError as e:
                emit(
                    "qa_start",
                    tenant_id=tenant_id,
                    result="tenant_rejected",
                    request_id=request_id,
                )
                emit(
                    "qa_end",
                    tenant_id=tenant_id,
                    result="tenant_rejected",
                    request_id=request_id,
                )
                return e.user_message

        emit("qa_start", tenant_id=tenant_id, result="ok", request_id=request_id)

        ticket_or_msg = _admit_or_reject(user_id)
        if isinstance(ticket_or_msg, str):
            emit(
                "qa_end",
                tenant_id=tenant_id,
                result="rate_limited",
                request_id=request_id,
            )
            return ticket_or_msg
        ticket = ticket_or_msg

        cache = get_qa_cache()
        if s.mw_cache_enabled and tenant_id:
            hit = cache.get(tenant_id, user_id, modality, query)
            if hit is not None:
                emit(
                    "cache_hit",
                    tenant_id=tenant_id,
                    result="hit",
                    request_id=request_id,
                )
                emit(
                    "qa_end",
                    tenant_id=tenant_id,
                    result="cache_hit",
                    request_id=request_id,
                )
                return hit  # type: ignore[return-value]
            emit(
                "cache_miss",
                tenant_id=tenant_id,
                result="miss",
                request_id=request_id,
            )

        try:
            result = runner()
        except (DependencyExhaustedError, DependencyTimeoutError):
            emit(
                "qa_end",
                tenant_id=tenant_id,
                result="dep_unavailable",
                request_id=request_id,
            )
            return DEP_UNAVAILABLE_USER_MESSAGE

        if (
            s.mw_cache_enabled
            and tenant_id
            and _is_cacheable_success(result)
        ):
            cache.set(tenant_id, user_id, modality, query, result)

        emit(
            "qa_end",
            tenant_id=tenant_id,
            result=_end_result_label(result),
            request_id=request_id,
        )
        return result
    finally:
        if ticket is not None:
            ticket.release()
        reset_request_context(tokens)


async def run_qa_middleware_async(
    user_id: str,
    arunner: Callable[[], Awaitable[T]],
    *,
    tenant_id: str | None,
    query: str = "",
    modality: str = "text",
) -> T | str:
    s = get_settings()
    request_id = uuid.uuid4().hex
    tokens = set_request_context(tenant_id, request_id)
    ticket = None
    try:
        if s.mw_tenant_required:
            try:
                tenant_id = validate_tenant_id(tenant_id)
            except TenantRejectedError as e:
                emit(
                    "qa_start",
                    tenant_id=tenant_id,
                    result="tenant_rejected",
                    request_id=request_id,
                )
                emit(
                    "qa_end",
                    tenant_id=tenant_id,
                    result="tenant_rejected",
                    request_id=request_id,
                )
                return e.user_message

        emit("qa_start", tenant_id=tenant_id, result="ok", request_id=request_id)

        ticket_or_msg = _admit_or_reject(user_id)
        if isinstance(ticket_or_msg, str):
            emit(
                "qa_end",
                tenant_id=tenant_id,
                result="rate_limited",
                request_id=request_id,
            )
            return ticket_or_msg
        ticket = ticket_or_msg

        cache = get_qa_cache()
        if s.mw_cache_enabled and tenant_id:
            hit = cache.get(tenant_id, user_id, modality, query)
            if hit is not None:
                emit(
                    "cache_hit",
                    tenant_id=tenant_id,
                    result="hit",
                    request_id=request_id,
                )
                emit(
                    "qa_end",
                    tenant_id=tenant_id,
                    result="cache_hit",
                    request_id=request_id,
                )
                return hit  # type: ignore[return-value]
            emit(
                "cache_miss",
                tenant_id=tenant_id,
                result="miss",
                request_id=request_id,
            )

        try:
            result = await arunner()
        except (DependencyExhaustedError, DependencyTimeoutError):
            emit(
                "qa_end",
                tenant_id=tenant_id,
                result="dep_unavailable",
                request_id=request_id,
            )
            return DEP_UNAVAILABLE_USER_MESSAGE

        if (
            s.mw_cache_enabled
            and tenant_id
            and _is_cacheable_success(result)
        ):
            cache.set(tenant_id, user_id, modality, query, result)

        emit(
            "qa_end",
            tenant_id=tenant_id,
            result=_end_result_label(result),
            request_id=request_id,
        )
        return result
    finally:
        if ticket is not None:
            ticket.release()
        reset_request_context(tokens)
