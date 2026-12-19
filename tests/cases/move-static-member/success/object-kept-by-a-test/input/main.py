import io
import unittest


class T:
    def describe(self):
        return "T"


class S:
    @staticmethod
    def rate():  # |rate
        return 3

    def total(self):
        return 2


class Tests(unittest.TestCase):
    def setUp(self):
        self.order = S()

    def test_total(self):
        self.assertEqual(self.order.total() * S.rate(), 6)


result = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
assert result.testsRun == 1 and result.wasSuccessful()
