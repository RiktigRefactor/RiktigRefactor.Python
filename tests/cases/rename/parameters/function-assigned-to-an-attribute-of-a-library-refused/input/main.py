import sys


def report(exc_type, value, traceback):  # |exc_type
    print(exc_type.__name__, value)


sys.excepthook = report
assert sys.excepthook is report
