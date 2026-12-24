log = []


def note(value):
    log.append(value)
    return value


def total():
    first = note(1)  # |first
    return note(2) + first


assert total() == 3
assert log == [1, 2]
