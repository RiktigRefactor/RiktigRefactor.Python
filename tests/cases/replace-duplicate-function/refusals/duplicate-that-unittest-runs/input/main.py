import unittest

ran = []


def prepare():
    ran.append("prepare")


def setUpModule():  # |setUpModule
    ran.append("prepare")


class OrderTest(unittest.TestCase):
    def test_total(self):
        setUpModule()


unittest.main(exit=False, argv=["main"])
assert ran == ["prepare", "prepare"]
