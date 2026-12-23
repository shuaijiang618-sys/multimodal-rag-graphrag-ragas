import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from utils.context_budget import (
    count_turns,
    normalize_memory_text,
    pack_short_context,
    split_window,
    truncate_summary,
)


def _hist(n_turns: int):
    msgs = []
    for i in range(n_turns):
        msgs.append(HumanMessage(content=f"q{i}"))
        msgs.append(AIMessage(content=f"a{i}"))
    return msgs


def test_split_window_overflow_not_full():
    msgs = _hist(5)
    overflow, recent = split_window(msgs, 3)
    assert count_turns(recent) == 3
    assert count_turns(overflow) == 2
    assert "q4" in recent[-2].content


def test_pack_with_summary():
    msgs = _hist(4)
    packed = pack_short_context(msgs, "早期讨论过 watermark", 2)
    assert isinstance(packed[0], SystemMessage)
    assert packed[0].content.startswith("会话摘要：")
    assert count_turns(packed[1:]) == 2


def test_pack_without_summary():
    msgs = _hist(2)
    packed = pack_short_context(msgs, "", 2)
    assert not any(isinstance(m, SystemMessage) for m in packed)


def test_normalize_and_truncate():
    assert normalize_memory_text("  a   b  ") == "a b"
    assert truncate_summary("abcdef", 4) == "abc…"
    assert truncate_summary("ab", 10) == "ab"


def test_tool_messages_in_same_turn():
    msgs = [
        HumanMessage(content="q0"),
        ToolMessage(content="t", tool_call_id="1"),
        AIMessage(content="a0"),
        HumanMessage(content="q1"),
        AIMessage(content="a1"),
    ]
    assert count_turns(msgs) == 2
    _, recent = split_window(msgs, 1)
    assert count_turns(recent) == 1
    assert recent[0].content == "q1"
