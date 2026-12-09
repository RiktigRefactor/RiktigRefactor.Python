import pytest


@pytest.fixture(name="db")
def make_db():  # |make_db
    return 5


def test_one(db):
    assert db == 5
