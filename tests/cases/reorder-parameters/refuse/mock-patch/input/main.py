from unittest import mock

import arithmetic

with mock.patch("arithmetic.subtract") as fake:
    arithmetic.difference()
assert fake.mock_calls == [mock.call(5, 3)]
