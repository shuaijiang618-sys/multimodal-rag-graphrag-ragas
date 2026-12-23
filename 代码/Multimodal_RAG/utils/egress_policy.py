"""Application-layer egress allowlist (Plan D6–D9, D24–D25)."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import List, Optional

from utils.settings import get_settings

log = logging.getLogger(__name__)

EGRESS_DENY_USER_MESSAGE = "出站目标不在允许名单，工具调用被拒绝。"

_SUFFIX_RE = re.compile(r"^\*\.([a-z0-9.-]+)$", re.IGNORECASE)
_EXACT_RE = re.compile(r"^[a-z0-9._:-]+$", re.IGNORECASE)


@dataclass(frozen=True)
class AllowRule:
    kind: str  # "exact" | "suffix"
    value: str  # host or suffix domain without "*."


class EgressDeniedError(Exception):
    def __init__(self, reason: str = "deny", message: str = EGRESS_DENY_USER_MESSAGE):
        self.reason = reason
        self.user_message = message
        super().__init__(message)


def parse_allowlist(raw: Optional[str]) -> List[AllowRule]:
    if raw is None or str(raw).strip() == "":
        return []
    rules: List[AllowRule] = []
    for part in str(raw).split(","):
        item = part.strip().lower()
        if not item:
            continue
        m = _SUFFIX_RE.match(item)
        if m:
            rules.append(AllowRule("suffix", m.group(1)))
            continue
        if item.startswith("*"):
            log.warning("[egress-config] EGRESS_ALLOWLIST invalid rule %r ignored", part)
            continue
        if _EXACT_RE.match(item):
            rules.append(AllowRule("exact", item))
        else:
            log.warning("[egress-config] EGRESS_ALLOWLIST invalid rule %r ignored", part)
    return rules


def host_allowed(host: str, rules: List[AllowRule]) -> bool:
    if not rules:
        return False
    h = (host or "").strip().lower()
    if not h:
        return False
    for r in rules:
        if r.kind == "exact" and h == r.value:
            return True
        if r.kind == "suffix":
            if h == r.value or h.endswith("." + r.value):
                return True
    return False


def assert_egress_allowed(host: str, rules: Optional[List[AllowRule]] = None) -> None:
    try:
        if rules is None:
            rules = parse_allowlist(get_settings().egress_allowlist)
        if host_allowed(host, rules):
            return
        log.warning("[egress-deny] host=%s result=deny", host)
        raise EgressDeniedError("deny")
    except EgressDeniedError:
        raise
    except Exception:
        log.exception("[egress-deny] host=%s result=fault", host)
        raise EgressDeniedError("policy_fault")
