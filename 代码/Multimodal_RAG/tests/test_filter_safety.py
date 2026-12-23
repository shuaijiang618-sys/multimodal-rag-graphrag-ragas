import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.filter_safety import (
    FilterValidationError,
    build_user_eq_filter,
    validate_user_id,
)

OTHER_USER_BODY = "OTHER_USER_PRIVATE_CONTEXT_XYZ"


def test_valid_id():
    assert validate_user_id("  Alice_1  ") == "Alice_1"
    assert build_user_eq_filter("ZS") == 'user == "ZS"'


@pytest.mark.parametrize(
    "bad",
    [None, "", "   ", "a" * 65, 'x"or', "a or b", "用户", "a b", "a;b"],
)
def test_invalid_ids(bad):
    with pytest.raises(FilterValidationError) as ei:
        validate_user_id(bad)
    assert OTHER_USER_BODY not in str(ei.value)
    assert "过滤条件非法或用户标识无效" in str(ei.value)


def test_build_rejects_injection():
    with pytest.raises(FilterValidationError):
        build_user_eq_filter('ZS" or user == "V')
