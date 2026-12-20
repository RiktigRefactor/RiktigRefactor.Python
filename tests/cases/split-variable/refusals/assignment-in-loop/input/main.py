def f():
    seen = []
    current = 0
    for step in range(3):
        seen.append(current)
        current = step * 10  # |current
    return seen


assert f() == [0, 0, 10]
