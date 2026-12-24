def pairs():
    shared = (1, 2)
    first = shared
    second = shared
    return first, second


assert pairs() == ((1, 2), (1, 2))
