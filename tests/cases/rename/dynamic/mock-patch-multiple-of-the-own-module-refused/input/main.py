from unittest import mock

LIMIT = 1  # |LIMIT


def limit():
    return LIMIT


with mock.patch.multiple(__name__, LIMIT=99):
    assert limit() == 99
assert limit() == 1
