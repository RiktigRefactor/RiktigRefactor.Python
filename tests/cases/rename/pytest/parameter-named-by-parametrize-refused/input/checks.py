import pytest


@pytest.mark.parametrize("value", [1, 2])
def test_positive(value):  # |value
    assert value > 0
