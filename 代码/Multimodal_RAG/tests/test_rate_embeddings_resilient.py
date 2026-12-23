import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_embeddings_no_blocking_sleep_limiter():
    src = (ROOT / "utils" / "embeddings_utils.py").read_text(encoding="utf-8")
    assert "resilient_call" in src
    assert "time.sleep(sleep_sec)" not in src
    assert "禁止无限 sleep" in src or "非阻塞许可" in src


def test_limiter_raises_429_without_sleep():
    from utils.embeddings_utils import FixedWindowRateLimiter
    import pytest

    lim = FixedWindowRateLimiter(limit=1, window_seconds=60)
    lim.acquire()
    with pytest.raises(RuntimeError) as ei:
        lim.acquire()
    assert "429" in str(ei.value)
