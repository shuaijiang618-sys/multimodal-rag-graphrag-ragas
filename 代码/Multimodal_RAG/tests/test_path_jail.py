import logging
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.path_jail import PathJailError, assert_readable_path
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for k in (
        "RAG_OUTPUT_DIR",
        "RAG_IMAGES_DIR",
        "RAG_ALLOWED_READ_ROOTS",
        "RAG_UPLOAD_DIR",
    ):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def _set_root(monkeypatch, root: Path):
    monkeypatch.setenv("RAG_OUTPUT_DIR", str(root))
    clear_settings_cache()


def test_j1_in_root_readable(monkeypatch, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    f = root / "ok.png"
    f.write_bytes(b"pngdata")
    _set_root(monkeypatch, root)
    assert assert_readable_path(str(f)) == f.resolve()


def test_j2_dotdot_escape(monkeypatch, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    secret = tmp_path / "secret.txt"
    secret.write_text("SENSITIVE_BODY_XYZ", encoding="utf-8")
    _set_root(monkeypatch, root)
    attack = str(root / ".." / "secret.txt")
    with pytest.raises(PathJailError) as ei:
        assert_readable_path(attack)
    assert ei.value.code == "outside_root"
    assert "SENSITIVE_BODY_XYZ" not in str(ei.value)


def test_j3_absolute_outside(monkeypatch, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "out.txt"
    outside.write_text("OUTSIDE", encoding="utf-8")
    _set_root(monkeypatch, root)
    with pytest.raises(PathJailError) as ei:
        assert_readable_path(str(outside))
    assert ei.value.code == "outside_root"


def test_j4_empty_roots(monkeypatch, tmp_path):
    clear_settings_cache()
    with pytest.raises(PathJailError) as ei:
        assert_readable_path(str(tmp_path / "x"))
    assert ei.value.code == "roots_empty"
    assert "允许读路径根未配置" in str(ei.value)


def test_j5_no_body_in_error_or_log(monkeypatch, tmp_path, caplog):
    root = tmp_path / "root"
    root.mkdir()
    sentinel = "SENTINEL_FILE_BODY_99"
    outside = tmp_path / "leak.txt"
    outside.write_text(sentinel, encoding="utf-8")
    _set_root(monkeypatch, root)
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(PathJailError) as ei:
            assert_readable_path(str(outside))
    assert sentinel not in str(ei.value)
    assert sentinel not in caplog.text


def test_b2_directory_rejected(monkeypatch, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    _set_root(monkeypatch, root)
    with pytest.raises(PathJailError) as ei:
        assert_readable_path(str(root))
    assert ei.value.code == "not_a_file"


def test_b3_symlink_escape(monkeypatch, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "secret.bin"
    outside.write_bytes(b"secret")
    link = root / "link.bin"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("symlink not supported")
    _set_root(monkeypatch, root)
    with pytest.raises(PathJailError) as ei:
        assert_readable_path(str(link))
    assert ei.value.code == "outside_root"


def test_b7_relative_under_root(monkeypatch, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    f = root / "rel.png"
    f.write_bytes(b"x")
    _set_root(monkeypatch, root)
    assert assert_readable_path("rel.png") == f.resolve()


def test_b7_relative_illegal(monkeypatch, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    _set_root(monkeypatch, root)
    with pytest.raises(PathJailError) as ei:
        assert_readable_path("../nope.png")
    assert ei.value.code in {"outside_root", "not_found"}


def test_not_found_in_root(monkeypatch, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    _set_root(monkeypatch, root)
    with pytest.raises(PathJailError) as ei:
        assert_readable_path(str(root / "missing.png"))
    assert ei.value.code == "not_found"


def test_e5_permission(monkeypatch, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    f = root / "denied.png"
    f.write_bytes(b"x")
    _set_root(monkeypatch, root)

    real_exists = Path.exists
    real_is_file = Path.is_file

    def exists_ok(self):
        if self.resolve() == f.resolve():
            return True
        return real_exists(self)

    def is_file_raises(self):
        if self.resolve() == f.resolve():
            raise PermissionError("denied")
        return real_is_file(self)

    with patch.object(Path, "exists", exists_ok), patch.object(Path, "is_file", is_file_raises):
        with pytest.raises(PathJailError) as ei:
            assert_readable_path(str(f))
        assert ei.value.code == "permission"
