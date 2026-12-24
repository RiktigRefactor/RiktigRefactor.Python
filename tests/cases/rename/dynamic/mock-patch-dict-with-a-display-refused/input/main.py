from unittest import mock

import lib

with mock.patch.dict("lib.__dict__", {"describe": lambda: "patched"}):
    assert lib.report() == "patched"
assert lib.report() == "original"
