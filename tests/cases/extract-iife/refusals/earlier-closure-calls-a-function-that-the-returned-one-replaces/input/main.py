def make(function):
    callers.append(lambda: function())
    # [
    def function():
        return 2

    return function
    # ]


callers = []
assert make(lambda: 1)() == 2
assert callers[0]() == 2
