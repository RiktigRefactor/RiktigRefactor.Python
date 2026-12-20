def numbers():
    yield 1


assert list(numbers()) == [1]
