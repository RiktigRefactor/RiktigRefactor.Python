import pytest


@pytest.fixture(name="db")
def build_database():
    return 5


def test_one(db):
    assert db == 5
