"""Thin compatibility layer — values come from Settings (Plan D2)."""

from utils.settings import get_settings

_s = get_settings()

OPENAI_API_KEY = _s.openai_api_key
DEEPSEEK_API_KEY = _s.deepseek_api_key
ZHIPU_API_KEY = _s.zhipu_api_key
MINIMAX_API_KEY = _s.minimax_api_key
ALIBABA_API_KEY = _s.alibaba_api_key
K2_API_KEY = _s.k2_api_key

K2_BASE_URL = _s.k2_base_url
ALIBABA_BASE_URL = _s.alibaba_base_url
MINIMAX_BASE_URL = _s.minimax_base_url
OPENAI_BASE_URL = _s.openai_base_url
DEEPSEEK_BASE_URL = _s.deepseek_base_url

LOCAL_BASE_URL = _s.local_base_url
