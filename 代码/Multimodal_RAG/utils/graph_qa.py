"""Injectable GraphQA port (Plan D3–D5, D24)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Protocol


@dataclass
class GraphEvidence:
    id_or_key: str
    snippet: str


@dataclass
class GraphQAResult:
    answer: str
    evidence: list[GraphEvidence] = field(default_factory=list)


class GraphQAPort(Protocol):
    def is_ready(self) -> bool: ...

    def ask(self, question: str) -> GraphQAResult: ...


class NullGraphQA:
    def is_ready(self) -> bool:
        return False

    def ask(self, question: str) -> GraphQAResult:
        _ = question
        raise RuntimeError("graph_qa_not_ready")


_port: Optional[GraphQAPort] = None
_null = NullGraphQA()


def get_graph_qa() -> GraphQAPort:
    return _port if _port is not None else _null


def set_graph_qa_for_tests(port: GraphQAPort | None) -> None:
    global _port
    _port = port


def reset_graph_qa_for_tests() -> None:
    set_graph_qa_for_tests(None)
