from unittest import mock

import lib

with mock.patch("lib.Pricing", mock.Mock(discount=lambda: "patched")):
    print(lib.report())
    assert lib.report() == "original"
