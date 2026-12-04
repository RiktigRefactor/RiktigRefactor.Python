from unittest import mock

import lib

with mock.patch.multiple("lib", describe=lambda: "patched"):
    print(lib.report())
assert lib.report() == "original"
