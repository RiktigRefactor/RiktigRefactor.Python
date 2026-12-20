from unittest import mock

import app

with mock.patch("app.lib.Order.total", lambda self: 5):
    assert app.total() == 5
    print(app.total())
