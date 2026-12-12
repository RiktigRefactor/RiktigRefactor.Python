import types


def prices(amount):
    yield amount * 2 + 1  # [amount * 2]


def with_other_globals(generator):
    return types.FunctionType(generator.gi_code, {})


assert list(prices(4)) == [9]
assert list(with_other_globals(prices(0))(4)) == [9]
