#!/usr/bin/env python3
"""Config smoke checks (AC-C1). Use SMOKE_MOCK=1 to avoid real remote calls."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.settings import (
    clear_settings_cache,
    get_settings,
    require_embedding_keys,
    require_llm_keys,
    require_milvus,
    require_paths,
)


def _set_smoke_env() -> None:
    os.environ.setdefault("LLM_PROVIDER", "openai")
    os.environ.setdefault("OPENAI_API_KEY", "smoke-openai-key")
    os.environ.setdefault("OPENAI_BASE_URL", "https://example.com/v1")
    os.environ.setdefault("ENABLE_MULTIMODAL", "true")
    os.environ.setdefault("ALIBABA_API_KEY", "smoke-alibaba-key")
    os.environ.setdefault("ALIBABA_BASE_URL", "https://example.com/compatible")
    os.environ.setdefault("MILVUS_URI", "http://127.0.0.1:19530")
    os.environ.setdefault("MILVUS_USER", "root")
    os.environ.setdefault("MILVUS_PASSWORD", "smoke-pass")
    tmp = Path(tempfile.mkdtemp(prefix="rag_smoke_"))
    out = tmp / "output"
    imgs = tmp / "images"
    out.mkdir()
    imgs.mkdir()
    os.environ["RAG_OUTPUT_DIR"] = str(out)
    os.environ["RAG_IMAGES_DIR"] = str(imgs)


def main() -> int:
    mock = os.getenv("SMOKE_MOCK", "1") == "1"
    _set_smoke_env()
    clear_settings_cache()

    require_llm_keys()
    require_embedding_keys()
    require_milvus()
    require_paths()
    s = get_settings()

    # path write probe
    probe = s.rag_output_path / "smoke_probe.txt"
    probe.write_text("ok", encoding="utf-8")
    assert probe.is_file()

    if mock:
        if "pymilvus" not in sys.modules:
            sys.modules["pymilvus"] = MagicMock()
        from milvus_db import collections_operator as co

        co.reset_milvus_client()
        fake = MagicMock()
        with patch.object(co, "MilvusClient", return_value=fake) as ctor:
            client = co.get_milvus_client()
            assert client is fake
            assert ctor.call_args.kwargs["uri"] == s.milvus_uri
            assert ctor.call_args.kwargs["user"] == s.milvus_user
            assert ctor.call_args.kwargs["password"] == s.milvus_password

        import my_llm

        my_llm.reset_llm_clients()
        with patch.object(my_llm, "ChatOpenAI", return_value=MagicMock()) as ctor:
            my_llm.get_llm()
            assert ctor.call_args.kwargs["api_key"] == s.openai_api_key

    print("SMOKE_CONFIG OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
