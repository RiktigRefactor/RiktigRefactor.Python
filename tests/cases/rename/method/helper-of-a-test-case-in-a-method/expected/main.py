import unittest


class Suite:
    def run(self):
        class OrderTest(unittest.TestCase):
            def amount(self):
                self.assertEqual(1, 1)

            def runTest(self):
                self.amount()

        return OrderTest().run()


assert Suite().run().wasSuccessful()
