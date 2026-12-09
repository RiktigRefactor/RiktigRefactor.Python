import pytest


@pytest.fixture
def order():
    return 2


@pytest.fixture
def total(order):  # |order
    return order * 3


def test_one(total):
    assert total == 6
