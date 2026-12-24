from unittest import mock

import lib

with mock.patch("lib.json.dumps", lambda value: "patched"):
    assert lib.describe() == "original"
