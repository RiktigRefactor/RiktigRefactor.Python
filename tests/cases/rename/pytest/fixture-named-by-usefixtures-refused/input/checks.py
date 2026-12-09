import pytest

ran = []


@pytest.fixture
def prepared():  # |prepared
    ran.append("prepared")


@pytest.mark.usefixtures("prepared")
def test_one():
    assert ran == ["prepared"]
