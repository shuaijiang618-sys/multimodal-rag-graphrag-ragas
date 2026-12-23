import base64
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.embeddings_utils import image_to_base64
from utils.path_jail import PathJailError
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for k in ("RAG_OUTPUT_DIR", "RAG_IMAGES_DIR", "RAG_ALLOWED_READ_ROOTS", "RAG_UPLOAD_DIR"):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_in_root_encodes(monkeypatch, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    # minimal PNG header is enough for binary read
    f = root / "a.png"
    raw = b"\x89PNG\r\n\x1a\n" + b"fake"
    f.write_bytes(raw)
    monkeypatch.setenv("RAG_IMAGES_DIR", str(root))
    clear_settings_cache()
    api, store = image_to_base64(str(f))
    assert api.startswith("data:image/")
    assert base64.b64decode(api.split(",", 1)[1]) == raw
    assert Path(store).resolve() == f.resolve()


def test_outside_raises_no_success(monkeypatch, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "bad.png"
    outside.write_bytes(b"secret-bytes")
    monkeypatch.setenv("RAG_IMAGES_DIR", str(root))
    clear_settings_cache()
    with pytest.raises(PathJailError):
        image_to_base64(str(outside))
