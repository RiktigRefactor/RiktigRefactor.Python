from unittest import mock

import lib

try:
    with mock.patch("lib.summarize", lambda: "patched"):
        print(lib.report())
except AttributeError:
    print("lib has no summarize")
else:
    raise AssertionError("the patch found something")
