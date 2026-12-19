from unittest import mock

import lib

with mock.patch.object(lib, "describe", lambda: "patched"):
    print(lib.report())
assert lib.report() == "original"
