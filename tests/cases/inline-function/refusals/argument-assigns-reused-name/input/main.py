def pair(x, y):
    return [x, y]


def run(x):
    return pair(x, (x := 5))  # |pair


assert run(1) == [1, 5]
