def first():
    return -(lambda: 1000)()


def second():
    return -1000


assert first() == second() == -1000
