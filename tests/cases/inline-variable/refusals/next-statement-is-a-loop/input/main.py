log = []


def note(value):
    log.append(value)
    return value


def total():
    step = note(1)  # |step
    while sum(log) < step + 1:
        log.append(1)
    return log


assert total() == [1, 1]
