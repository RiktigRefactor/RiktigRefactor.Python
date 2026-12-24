import unittest

import shared
from shared import Orders  # |Orders

unittest.main(exit=False, argv=["main"])
assert shared.ran == ["test"]
