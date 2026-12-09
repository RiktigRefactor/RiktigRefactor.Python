from pytest import fixture


@fixture
def db():  # |db
    return 5


def test_one(db):
    assert db == 5
