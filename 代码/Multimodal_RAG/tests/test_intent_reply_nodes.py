import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from graph import intent_reply_nodes
from graph.intent_reply_nodes import (
    CHITCHAT_TEXT,
    REFUSE_TEXT,
    WEB_DISABLED_TEXT,
    chitchat_node,
    clarify_node,
    refuse_node,
    web_disabled_node,
)


def test_chitchat_fixed_template():
    out = chitchat_node({})
    assert out["final_response"] == CHITCHAT_TEXT
    assert out["messages"][0].content == CHITCHAT_TEXT


def test_clarify_ends_with_question_mark():
    out = clarify_node({})
    assert out["final_response"].endswith("？")


def test_clarify_with_slots():
    out = clarify_node({"intent_slots": {"missing": "具体版本号"}})
    assert "具体版本号" in out["final_response"]
    assert out["final_response"].endswith("？")


def test_refuse_fixed_full_text():
    out = refuse_node({})
    assert out["final_response"] == REFUSE_TEXT


def test_web_disabled_contains_phrase():
    out = web_disabled_node({})
    assert "联网未启用" in out["final_response"]
    assert out["final_response"] == WEB_DISABLED_TEXT


def test_reply_nodes_do_not_import_retriever():
    src = inspect.getsource(intent_reply_nodes)
    assert "search_context" not in src
    assert "retriever_node" not in src
    for fn in (chitchat_node, clarify_node, refuse_node, web_disabled_node):
        fn({})


def test_short_paths_set_skip_long_term_memory():
    for fn in (chitchat_node, clarify_node, refuse_node, web_disabled_node):
        out = fn({})
        assert out.get("skip_long_term_memory") is True
