import unittest

ran = []


def setUpModule():
    return ran.append("prepare")


class OrderTest(unittest.TestCase):
    def test_total(self):
        prepared = setUpModule()  # |setUpModule
        assert prepared is None


unittest.main(exit=False, argv=["main"])
assert ran == ["prepare", "prepare"]
