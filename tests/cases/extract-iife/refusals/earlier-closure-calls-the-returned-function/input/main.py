def make():
    callers.append(lambda: step())
    # [
    def step():
        return 1

    return step
    # ]


callers = []
assert make()() == 1
assert callers[0]() == 1
