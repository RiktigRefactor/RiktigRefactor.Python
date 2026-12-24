from unittest import mock

import lib

order = lib.make()
with mock.patch("lib.Order", None):
    assert order.double() == 10
