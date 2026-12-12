results = []


def run_now(function):
    results.append(function(4))
    return function


@run_now
def compute(value):
    return value * 2 + 1  # [value * 2]


assert results == [9]
assert compute(1) == 3
