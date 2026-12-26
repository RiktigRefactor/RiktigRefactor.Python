import unittest


class Suite:
    def run(self):
        class OrderTest(unittest.TestCase):
            def check(self):  # |check
                self.assertEqual(1, 1)

            def runTest(self):
                self.check()

        return OrderTest().run()


assert Suite().run().wasSuccessful()
