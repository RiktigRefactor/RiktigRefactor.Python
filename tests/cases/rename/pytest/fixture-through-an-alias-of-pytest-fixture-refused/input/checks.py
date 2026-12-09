import pytest

fx = pytest.fixture


@fx
def db():  # |db
    return 1


def test_a(db):
    assert db == 1
