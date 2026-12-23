import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.filter_safety import FilterValidationError, build_user_eq_filter
from utils.path_jail import PathJailError, assert_readable_path
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in ("RAG_OUTPUT_DIR", "RAG_IMAGES_DIR", "RAG_ALLOWED_READ_ROOTS", "RAG_UPLOAD_DIR"):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_c2_both_protections(monkeypatch, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("NOPE", encoding="utf-8")
    monkeypatch.setenv("RAG_IMAGES_DIR", str(root))
    clear_settings_cache()

    with pytest.raises(PathJailError) as pe:
        assert_readable_path(str(outside))
    with pytest.raises(FilterValidationError) as fe:
        build_user_eq_filter('evil" or user == "other')

    assert pe.value.code == "outside_root"
    assert "过滤条件非法或用户标识无效" in str(fe.value)
    assert pe.type is PathJailError
    assert fe.type is FilterValidationError
