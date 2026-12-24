from unittest import mock


def patch():
    mock.patch("builtins.max", lambda *numbers: "patched").start()
    return 5


def largest():
    return max(1, patch())  # [patch()]


assert largest() == 5
