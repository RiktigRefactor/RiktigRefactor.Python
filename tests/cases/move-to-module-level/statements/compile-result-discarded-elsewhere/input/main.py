from checker import check


def run():
    def _double(value):  # |_double
        return value * 2

    return _double(4)


check("_double = 1")
assert run() == 8
