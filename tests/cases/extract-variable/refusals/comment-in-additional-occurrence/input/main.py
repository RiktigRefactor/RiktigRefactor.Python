def pairs():
    first = (1, 2)  # [(1, 2)]
    second = (1,  # one
              2)
    return first, second


assert pairs() == ((1, 2), (1, 2))
