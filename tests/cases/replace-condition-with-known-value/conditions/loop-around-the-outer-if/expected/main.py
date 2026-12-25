def f(values):
    seen = []
    state = None
    for value in values:
        if state is None:
            seen.append(True)
        state = value
    return seen


assert f([1, None, 3]) == [True, True]
