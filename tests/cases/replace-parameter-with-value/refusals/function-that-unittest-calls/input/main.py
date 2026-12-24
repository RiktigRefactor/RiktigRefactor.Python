import unittest

patterns = []


def load_tests(loader, tests, pattern):  # |pattern
    patterns.append(pattern)
    return unittest.TestSuite()


load_tests(None, None, None)
result = unittest.main(exit=False, argv=["main"]).result
assert patterns == [None, None]
