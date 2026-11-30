import types


def run():
    def _double(value):  # |_double
        return value * 2

    return _double(4)


code = compile("_double", "<code>", "eval")
assert run() == 8
assert types.FunctionType(code, {"_double": 1})() == 1
