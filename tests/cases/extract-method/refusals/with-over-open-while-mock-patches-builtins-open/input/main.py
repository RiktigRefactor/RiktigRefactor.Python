import contextlib
from unittest import mock


def fails():
    raise KeyError("fails")


def last_step(path):
    step = "none"
    with open(path):
        # [
        step = "started"
        fails()
        # ]
    return step


with mock.patch("builtins.open", lambda path: contextlib.suppress(KeyError)):
    assert last_step(__file__) == "started"
