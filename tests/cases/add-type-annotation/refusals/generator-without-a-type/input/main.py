def numbers():  # |numbers
    yield 1
    return


assert list(numbers()) == [1]
