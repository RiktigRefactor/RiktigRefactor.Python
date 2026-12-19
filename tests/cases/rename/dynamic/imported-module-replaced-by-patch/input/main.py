from unittest import mock

import user

with mock.patch('user.lib') as fake:
    fake.qq.return_value = 5
    print(user.f())
    assert user.f() == 5
