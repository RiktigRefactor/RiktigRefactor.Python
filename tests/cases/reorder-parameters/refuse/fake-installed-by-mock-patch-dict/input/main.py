from unittest import mock

import lib


def fake(a, b):
    return "fake", a, b


with mock.patch.dict("lib.__dict__", f=fake):
    assert lib.g() == ("fake", 1, 2)
assert lib.g() == (1, 2)
