from unittest import mock

import lib

name = "ra" + "te"

with mock.patch.dict("lib.__dict__", {name: lambda: 3}):
    assert lib.price() == 3
