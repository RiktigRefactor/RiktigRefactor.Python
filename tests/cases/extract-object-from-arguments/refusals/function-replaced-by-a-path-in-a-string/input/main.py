from unittest import mock

import lib

with mock.patch("lib.quote", lambda price, quantity: [price, quantity]):
    assert lib.total() == [2, 3]
