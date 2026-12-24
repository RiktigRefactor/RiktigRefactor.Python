from unittest import mock

LIMIT = 1


def raise_limit():
    mock.patch.multiple(__name__, LIMIT=99).start()
    return 5


def check(limit, value):
    return value, limit


assert check(value=LIMIT, limit=raise_limit()) == (1, 5)
