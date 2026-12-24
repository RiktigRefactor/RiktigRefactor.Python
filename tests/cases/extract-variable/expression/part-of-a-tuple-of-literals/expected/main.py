def first():
    thousand = 1000
    return (thousand, 2)


def second():
    return (1000, 2)


assert first() == second() == (1000, 2)
