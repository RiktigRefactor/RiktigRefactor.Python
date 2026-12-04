import pytest

ran = []


@pytest.fixture
def order():  # |order
    return "total"


def test_total(order):
    ran.append(order)
