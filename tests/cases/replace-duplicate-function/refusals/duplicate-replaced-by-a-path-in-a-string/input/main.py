from unittest import mock

import shapes

with mock.patch("shapes.size", lambda width, height: 0):
    assert shapes.total() == 0
