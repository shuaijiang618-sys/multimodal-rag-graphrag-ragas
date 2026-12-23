import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.filter_safety import build_user_eq_filter
from utils.tenant_context import scoped_user_id


def test_tools_and_save_prefer_scoped_markers():
    tools = (ROOT / "graph" / "tools.py").read_text(encoding="utf-8")
    save = (ROOT / "graph" / "save_context.py").read_text(encoding="utf-8")
    assert "scoped_user_id" in tools
    assert "scoped_user_id" in save


def test_scoped_filter_shapes():
    a = scoped_user_id("tenantA", "u1")
    b = scoped_user_id("tenantB", "u1")
    assert "__" in a and "__" in b
    fa = build_user_eq_filter(a)
    fb = build_user_eq_filter(b)
    assert "tenantA" in fa and "tenantB" not in fa
    assert "tenantB" in fb and "tenantA" not in fb
