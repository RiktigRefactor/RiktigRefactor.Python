import contextlib


def open(path):
    return contextlib.suppress(KeyError)
