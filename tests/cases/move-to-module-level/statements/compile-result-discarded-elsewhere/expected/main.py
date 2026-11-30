from checker import check


def _double(value):
    return value * 2


def run():
    return _double(4)


check("_double = 1")
assert run() == 8
