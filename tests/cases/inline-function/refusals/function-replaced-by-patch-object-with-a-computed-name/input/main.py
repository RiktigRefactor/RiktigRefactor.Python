from unittest import mock

import lib

name = "ra" + "te"

with mock.patch.object(lib, name, lambda: 3):
    assert lib.price() == 3
