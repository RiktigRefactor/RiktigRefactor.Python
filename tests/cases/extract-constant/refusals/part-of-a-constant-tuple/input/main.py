def first():
    return (1000, 2)  # [1000]


def second():
    return (1000, 2)


assert first() is second()
