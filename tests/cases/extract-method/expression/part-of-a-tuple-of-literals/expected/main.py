def extracted():
    return 1000

def first():
    return (extracted(), 2)


def second():
    return (1000, 2)


assert first() == second() == (1000, 2)
