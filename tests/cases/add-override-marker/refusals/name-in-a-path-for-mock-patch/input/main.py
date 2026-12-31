from unittest import mock

import prices

assert str(prices.Rounded()) == "2"
try:
    with mock.patch("prices.override"):
        raise AssertionError("the name is there")
except AttributeError:
    pass
