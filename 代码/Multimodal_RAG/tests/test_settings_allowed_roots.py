import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.settings import clear_settings_cache, get_settings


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


def test_pathsep_split_and_skip_empty(monkeypatch, tmp_path):
    out = tmp_path / "out"
    img = tmp_path / "img"
    extra_a = tmp_path / "a"
    extra_b = tmp_path / "b"
    for p in (out, img, extra_a, extra_b):
        p.mkdir()
    roots_raw = os.pathsep.join([str(extra_a), "", str(extra_b)])
    monkeypatch.setenv("RAG_OUTPUT_DIR", str(out))
    monkeypatch.setenv("RAG_IMAGES_DIR", str(img))
    monkeypatch.setenv("RAG_ALLOWED_READ_ROOTS", roots_raw)
    clear_settings_cache()
    s = get_settings()
    roots = s.allowed_read_root_paths()
    assert roots[0] == out.resolve()
    assert roots[1] == img.resolve()
    assert extra_a.resolve() in roots
    assert extra_b.resolve() in roots
    assert len(roots) == 4


def test_only_output(monkeypatch, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setenv("RAG_OUTPUT_DIR", str(out))
    clear_settings_cache()
    roots = get_settings().allowed_read_root_paths()
    assert roots == [out.resolve()]


def test_all_empty_roots(monkeypatch):
    clear_settings_cache()
    assert get_settings().allowed_read_root_paths() == []


def test_upload_falls_back_to_images(monkeypatch, tmp_path):
    img = tmp_path / "img"
    img.mkdir()
    monkeypatch.setenv("RAG_IMAGES_DIR", str(img))
    clear_settings_cache()
    assert get_settings().upload_dir_path() == img.resolve()


def test_upload_uses_explicit_dir(monkeypatch, tmp_path):
    img = tmp_path / "img"
    up = tmp_path / "up"
    img.mkdir()
    up.mkdir()
    monkeypatch.setenv("RAG_IMAGES_DIR", str(img))
    monkeypatch.setenv("RAG_UPLOAD_DIR", str(up))
    clear_settings_cache()
    assert get_settings().upload_dir_path() == up.resolve()
