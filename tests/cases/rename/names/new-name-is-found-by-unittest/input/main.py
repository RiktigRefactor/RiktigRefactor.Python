import unittest

ran = []


def prepare():  # |prepare
    ran.append("prepare")


class OrderTest(unittest.TestCase):
    def test_total(self):
        ran.append("test")


unittest.main(exit=False, argv=["main"])
assert ran == ["test"]
