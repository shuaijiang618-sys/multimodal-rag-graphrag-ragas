import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in ("MILVUS_URI", "MILVUS_USER", "MILVUS_PASSWORD", "MILVUS_DB_NAME"):
        monkeypatch.delenv(k, raising=False)
    # Allow importing without real pymilvus installed
    if "pymilvus" not in sys.modules:
        sys.modules["pymilvus"] = MagicMock()
    from utils.settings import clear_settings_cache

    clear_settings_cache()
    # Reload operator cleanly if needed
    if "milvus_db.collections_operator" in sys.modules:
        del sys.modules["milvus_db.collections_operator"]
    yield
    clear_settings_cache()


def test_get_milvus_client_requires_config():
    from utils.settings import ConfigMissingError, clear_settings_cache
    from milvus_db.collections_operator import get_milvus_client, reset_milvus_client

    clear_settings_cache()
    reset_milvus_client()
    with pytest.raises(ConfigMissingError) as ei:
        get_milvus_client()
    assert "MILVUS_URI" in ei.value.names


def test_get_milvus_client_passes_settings(monkeypatch):
    monkeypatch.setenv("MILVUS_URI", "http://milvus.test:19530")
    monkeypatch.setenv("MILVUS_USER", "u1")
    monkeypatch.setenv("MILVUS_PASSWORD", "p1")
    from utils.settings import clear_settings_cache
    from milvus_db import collections_operator as co

    clear_settings_cache()
    co.reset_milvus_client()
    fake = MagicMock()
    with patch.object(co, "MilvusClient", return_value=fake) as ctor:
        client = co.get_milvus_client()
        assert client is fake
        ctor.assert_called_once_with(
            uri="http://milvus.test:19530",
            user="u1",
            password="p1",
        )
        assert co.get_milvus_client() is fake
