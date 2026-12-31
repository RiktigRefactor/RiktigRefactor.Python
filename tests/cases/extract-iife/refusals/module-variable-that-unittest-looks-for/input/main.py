import io
import unittest

loaded = []
RUN = unittest.TextTestRunner(stream=io.StringIO())


def note(loader, tests, pattern):
    loaded.append(1)
    return tests


# [
load_tests = note
program = unittest.main(argv=["x"], exit=False, testRunner=RUN)
# ]
assert loaded == [1]
