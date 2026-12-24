import unittest

patterns = []


def load_tests(loader, tests, pattern):  # |load_tests
    patterns.append((loader is None, tests is None, pattern))
    return unittest.TestSuite()


load_tests(None, None, None)
unittest.main(exit=False, argv=["main"])
assert patterns == [(True, True, None), (False, False, None)]
