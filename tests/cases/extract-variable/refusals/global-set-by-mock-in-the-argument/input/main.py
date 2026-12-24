from unittest import mock

LIMIT = 1


def raise_limit():
    mock.patch.multiple(__name__, LIMIT=99).start()
    return 5


def check():
    return [LIMIT, raise_limit()]  # [raise_limit()]


assert check() == [1, 5]
