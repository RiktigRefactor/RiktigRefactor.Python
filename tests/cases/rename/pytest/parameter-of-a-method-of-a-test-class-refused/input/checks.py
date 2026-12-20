import pytest


@pytest.fixture
def order():
    return 2


class TestOrder:
    def test_total(self, order):  # |order
        assert order == 2
