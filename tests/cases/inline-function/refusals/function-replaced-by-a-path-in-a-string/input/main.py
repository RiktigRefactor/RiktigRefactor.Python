from unittest import mock

import lib

with mock.patch("lib.rate", lambda: 3):
    assert lib.price() == 3
