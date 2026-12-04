from unittest import mock

import lib
import other

with mock.patch("other.describe", lambda: "patched"):
    print(lib.report(), other.describe())
assert lib.report() == "original"
