import pytest


@pytest.fixture
def order():
    return 7


def test_one(amount=2):  # |amount
    assert amount == 2
