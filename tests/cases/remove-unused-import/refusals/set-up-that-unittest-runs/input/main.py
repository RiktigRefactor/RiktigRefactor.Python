import unittest

import shared
from shared import setUpModule  # |setUpModule


class OrderTest(unittest.TestCase):
    def test_total(self):
        shared.ran.append("test")


unittest.main(exit=False, argv=["main"])
assert shared.ran == ["set up", "test"]
