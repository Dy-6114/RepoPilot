import pytest
from sample_pkg.math_utils import add, safe_divide


def test_add():
    assert add(2, 3) == 5


def test_safe_divide():
    assert safe_divide(10, 2) == 5.0
    with pytest.raises(ValueError, match="zero"):
        safe_divide(10, 0)
