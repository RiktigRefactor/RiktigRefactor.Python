from helpers import shared


@shared
def db():  # |db
    return 1


def test_a(db):
    assert db == 1
