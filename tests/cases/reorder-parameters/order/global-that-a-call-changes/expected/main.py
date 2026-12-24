CONSTANT = 5
changing = 1


def join(b, a):
    return a, b


def change():
    global changing
    changing += 1
    return changing


assert join(a=changing, b=change()) == (1, 2)
assert join(change(), CONSTANT) == (5, 3)
