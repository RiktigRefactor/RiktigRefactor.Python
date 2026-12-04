import pytest

ran = []


@pytest.fixture
def order():
    return "total"


def test_total(order):  # |order
    ran.append(order)
