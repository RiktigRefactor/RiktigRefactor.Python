from unittest import mock

LIMIT = 1


def raise_limit():
    mock.patch.multiple(__name__, LIMIT=99).start()
    return 5


def check(value, limit):  # |check
    return value, limit


assert check(LIMIT, raise_limit()) == (1, 5)
