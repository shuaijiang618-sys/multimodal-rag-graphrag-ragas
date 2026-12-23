from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_qa_graph_mounts_graph_nodes():
    src = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "graph_qa_node" in src
    assert "graph_answer_node" in src
    assert 'wrap_node("graph_qa_node"' in src
    assert 'wrap_node("graph_answer_node"' in src
    assert "route_evaluate_node" in src
    assert "route_after_graph_qa" in src
    assert "interrupt_before" in src
    assert "human_approval" in src
