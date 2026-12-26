import unittest


class OrderTest(unittest.TestCase):
    def test_total(self):  # |test_total
        self.assertEqual(1, 1)


result = unittest.TestResult()
unittest.defaultTestLoader.loadTestsFromTestCase(OrderTest).run(result)
assert result.testsRun == 1
