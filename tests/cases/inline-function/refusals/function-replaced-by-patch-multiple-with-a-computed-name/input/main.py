from unittest import mock

import lib

fakes = {"ra" + "te": lambda: 3}

with mock.patch.multiple("lib", **fakes):
    assert lib.price() == 3
