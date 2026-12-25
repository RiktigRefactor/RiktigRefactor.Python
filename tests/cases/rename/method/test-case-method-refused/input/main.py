import unittest


class OrderTest(unittest.TestCase):
    def test_total(self):  # |test_total
        self.assertEqual(3, 3)


found = unittest.defaultTestLoader.loadTestsFromTestCase(OrderTest)
assert found.countTestCases() == 1
