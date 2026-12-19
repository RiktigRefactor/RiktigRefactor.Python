from unittest import mock

import lib
import other

with mock.patch("other.describe", lambda: "patched"):
    assert lib.report() == "original"
    assert other.describe() == "patched"
assert lib.report() == "original"
