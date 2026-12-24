CONSTANT = 5
changing = 1


def join(a, b):  # |join
    return a, b


def change():
    global changing
    changing += 1
    return changing


assert join(changing, change()) == (1, 2)
assert join(CONSTANT, change()) == (5, 3)
