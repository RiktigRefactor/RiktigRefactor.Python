from unittest import mock

import b
from a import S

with mock.patch('b.len', lambda x: 99, create=True):
    print(S.m([1, 2]))
    assert S.m([1, 2]) == 2
