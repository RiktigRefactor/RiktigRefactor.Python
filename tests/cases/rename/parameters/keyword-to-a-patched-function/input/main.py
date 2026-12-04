from unittest import mock

import lib

with mock.patch('lib.f', lambda qq: qq * 10):
    print(lib.g())
    assert lib.g() == 10
