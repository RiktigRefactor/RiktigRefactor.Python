from unittest import mock

import lib
import prices

with mock.patch("lib.rate", lambda: 3):
    assert lib.rate() == 3
    assert prices.price() == 2
