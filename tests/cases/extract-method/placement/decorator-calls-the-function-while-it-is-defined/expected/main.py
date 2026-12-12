results = []


def run_now(function):
    results.append(function(4))
    return function


def double(value):
    return value * 2

@run_now
def compute(value):
    return double(value) + 1


assert results == [9]
assert compute(1) == 3
