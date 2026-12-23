"""Shared QA entry: admission + middleware hook (Plan D17/D28)."""

from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable, TypeVar, Union

from utils.admission_control import (
    OVERLOAD_USER_MESSAGE,
    AdmissionTicket,
    RateLimitedError,
    get_admission_controller,
)
from utils.resilient_call import DependencyExhaustedError, DependencyTimeoutError

log = logging.getLogger(__name__)

DEP_UNAVAILABLE_USER_MESSAGE = "依赖服务暂时不可用，请稍后再试。"

T = TypeVar("T")
_UNSET = object()


def admit_or_reject(user_id: str) -> Union[AdmissionTicket, str]:
    """For async generators: ticket on success, overload message string on reject."""
    controller = get_admission_controller()
    try:
        return controller.try_enter(user_id)
    except RateLimitedError as e:
        log.warning("[rate-limit] reason=%s", e.reason)
        return e.user_message or OVERLOAD_USER_MESSAGE


def run_qa_guarded(
    user_id: str,
    runner: Callable[[], T],
    *,
    tenant_id: Any = _UNSET,
    query: str = "",
    modality: str = "text",
) -> T | str:
    # Plan D28: explicit tenant_id= → middleware; omit kwarg → legacy admit path
    if tenant_id is not _UNSET:
        from utils.qa_middleware import run_qa_middleware_sync

        return run_qa_middleware_sync(
            user_id,
            runner,
            tenant_id=tenant_id,
            query=query,
            modality=modality,
        )

    ticket_or_msg = admit_or_reject(user_id)
    if isinstance(ticket_or_msg, str):
        return ticket_or_msg
    ticket = ticket_or_msg
    try:
        return runner()
    except (DependencyExhaustedError, DependencyTimeoutError) as e:
        log.warning("[dep-exhausted] entry dep_error=%s", type(e).__name__)
        return DEP_UNAVAILABLE_USER_MESSAGE
    finally:
        ticket.release()


async def run_qa_guarded_async(
    user_id: str,
    arunner: Callable[[], Awaitable[T]],
    *,
    tenant_id: Any = _UNSET,
    query: str = "",
    modality: str = "text",
) -> T | str:
    if tenant_id is not _UNSET:
        from utils.qa_middleware import run_qa_middleware_async

        return await run_qa_middleware_async(
            user_id,
            arunner,
            tenant_id=tenant_id,
            query=query,
            modality=modality,
        )

    ticket_or_msg = admit_or_reject(user_id)
    if isinstance(ticket_or_msg, str):
        return ticket_or_msg
    ticket = ticket_or_msg
    try:
        return await arunner()
    except (DependencyExhaustedError, DependencyTimeoutError) as e:
        log.warning("[dep-exhausted] entry dep_error=%s", type(e).__name__)
        return DEP_UNAVAILABLE_USER_MESSAGE
    finally:
        ticket.release()
