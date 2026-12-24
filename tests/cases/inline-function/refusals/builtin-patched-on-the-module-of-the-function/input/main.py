from unittest import mock

import shop

with mock.patch("configfile.open", mock.mock_open(read_data="rate=2")):
    assert shop.load("no such file") == "rate=2"
