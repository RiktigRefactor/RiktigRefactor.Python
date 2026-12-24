import unittest

ran = []


class Case(unittest.TestCase):
    pass


class Orders(Case):
    def test_total(self):
        ran.append("test")
