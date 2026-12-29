from unittest import mock

import lib
import other

name = "ra" + "te"

with mock.patch.multiple("other", **{name: lambda: 3}), mock.patch.object(
    other, name, lambda: 4
):
    assert lib.price() == 2
