def numbers():
    yield 1
    # [
    yield 2
    return
    # ]


assert list(numbers()) == [1, 2]
