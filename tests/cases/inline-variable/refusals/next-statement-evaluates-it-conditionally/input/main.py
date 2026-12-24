log = []


def note(value):
    log.append(value)
    return value


def total(flag):
    first = note(1)  # |first
    return flag and first


assert total(False) is False
assert log == [1]
