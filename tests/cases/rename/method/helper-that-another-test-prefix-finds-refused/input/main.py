import unittest


class OrderTest(unittest.TestCase):
    def check_total(self):  # |check_total
        self.assertEqual(1, 1)


loader = unittest.TestLoader()
loader.testMethodPrefix = "check"
result = unittest.TestResult()
loader.loadTestsFromTestCase(OrderTest).run(result)
assert result.testsRun == 1
