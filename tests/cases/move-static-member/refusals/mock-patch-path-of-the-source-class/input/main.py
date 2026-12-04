from unittest import mock

import lib

with mock.patch("lib.Order", mock.Mock(discount=lambda: "patched")):
    print(lib.report())
    assert lib.report() == "patched"
