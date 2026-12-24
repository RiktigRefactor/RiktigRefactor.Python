def join(b, a):
    return a, b


def call():
    changing = 1
    constant = 5

    def change():
        nonlocal changing
        changing += 1
        return changing

    return join(a=changing, b=change()), join(change(), constant)


assert call() == ((1, 2), (5, 3))
