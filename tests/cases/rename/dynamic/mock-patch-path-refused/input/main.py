from unittest import mock

import lib

with mock.patch("lib.describe", lambda: "patched"):
    print(lib.report())
assert lib.report() == "original"
