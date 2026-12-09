import pytest


@pytest.fixture
def db():  # |db
    return 5


def test_one(request):
    assert request.getfixturevalue("db") == 5
