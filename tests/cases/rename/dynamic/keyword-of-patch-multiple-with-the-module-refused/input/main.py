from unittest import mock

import lib

with mock.patch.multiple(lib, describe=lambda: "patched"):
    assert lib.describe() == "patched"
assert lib.describe() == "real"
