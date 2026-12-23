import asyncio
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class _FakeAnn:
    def __init__(self, *args, **kwargs):
        self.expr = kwargs.get("expr")
        self.args = args
        self.kwargs = kwargs


_pymilvus = MagicMock()
_pymilvus.AnnSearchRequest = _FakeAnn
_pymilvus.WeightedRanker = MagicMock(return_value=MagicMock())
sys.modules["pymilvus"] = _pymilvus

for _m in (
    "ragas",
    "ragas.embeddings",
    "ragas.llms",
    "ragas.metrics",
    "zhipuai",
):
    sys.modules.setdefault(_m, MagicMock())

from utils.filter_safety import FilterValidationError

tools_mod = importlib.import_module("graph.tools")


def test_valid_user_passes_expr():
    captured = {}

    class FakeClient:
        def hybrid_search(self, **kwargs):
            captured["reqs"] = kwargs["reqs"]
            hit = MagicMock()
            hit.get = lambda k: "ctx" if k == "context_text" else None
            return [[hit]]

    async def _score(*a, **k):
        return 1.0

    fake_ev = MagicMock()
    fake_ev.evaluate_context = _score
    with patch.object(tools_mod, "call_dashscope_once", return_value=(True, [0.1], 200, None)), \
         patch.object(tools_mod, "get_milvus_client", return_value=FakeClient()), \
         patch.object(tools_mod, "rag_evaluator", fake_ev):
        result = asyncio.run(tools_mod.search_context.coroutine(query="q", user_name="Alice"))
    assert isinstance(result, str)
    exprs = [r.expr for r in captured["reqs"]]
    # user filter retained; TTL lower-bound AND-ed (SPEC-CTX-MEMORY-001)
    assert all('user == "Alice"' in e for e in exprs)
    assert all("timestamp >=" in e for e in exprs)


def test_empty_user_does_not_search():
    client = MagicMock()
    with patch.object(tools_mod, "call_dashscope_once") as emb, \
         patch.object(tools_mod, "get_milvus_client", return_value=client):
        with pytest.raises(FilterValidationError):
            asyncio.run(tools_mod.search_context.coroutine(query="q", user_name=""))
        emb.assert_not_called()
        client.hybrid_search.assert_not_called()


def test_injection_does_not_search():
    client = MagicMock()
    with patch.object(tools_mod, "call_dashscope_once") as emb, \
         patch.object(tools_mod, "get_milvus_client", return_value=client):
        with pytest.raises(FilterValidationError):
            asyncio.run(tools_mod.search_context.coroutine(query="q", user_name='x" or user == "y'))
        emb.assert_not_called()
        client.hybrid_search.assert_not_called()


def test_query_failure_no_unfiltered_retry():
    calls = {"n": 0}

    class FakeClient:
        def hybrid_search(self, **kwargs):
            calls["n"] += 1
            raise RuntimeError("boom")

    with patch.object(tools_mod, "call_dashscope_once", return_value=(True, [0.1], 200, None)), \
         patch.object(tools_mod, "get_milvus_client", return_value=FakeClient()):
        result = asyncio.run(tools_mod.search_context.coroutine(query="q", user_name="Bob"))
    assert result == "上下文检索失败"
    assert calls["n"] == 1


def test_tools_source_no_handwritten_concat():
    text = (ROOT / "graph" / "tools.py").read_text(encoding="utf-8")
    assert "f'user ==" not in text
    assert 'f"user ==' not in text
