import pytest


@pytest.fixture
def db():
    return 5


def test_one(db):  # |db
    assert db == 5
