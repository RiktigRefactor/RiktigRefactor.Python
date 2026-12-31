import io
import unittest

ran = []
RUN = unittest.TextTestRunner(stream=io.StringIO())


def test_a(self):
    ran.append(1)


# [
T = type("T", (unittest.TestCase,), {"test_a": test_a})
program = unittest.main(argv=["x"], exit=False, testRunner=RUN)
# ]
assert ran == [1]
