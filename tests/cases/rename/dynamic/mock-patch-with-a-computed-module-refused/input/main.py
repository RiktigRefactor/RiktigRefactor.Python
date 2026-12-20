from unittest import mock

import lib

with mock.patch(f"{lib.__name__}.describe", lambda: "patched"):
    print(lib.report())
assert lib.report() == "original"
