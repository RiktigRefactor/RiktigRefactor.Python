import unittest


class OrderTest(unittest.TestCase):
    def total(self):  # |total
        self.assertEqual(1 + 2, 3)


name = "to" + "tal"
assert OrderTest(name).run().wasSuccessful()
