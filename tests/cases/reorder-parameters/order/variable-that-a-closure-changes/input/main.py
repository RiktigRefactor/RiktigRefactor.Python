def join(a, b):  # |join
    return a, b


def call():
    changing = 1
    constant = 5

    def change():
        nonlocal changing
        changing += 1
        return changing

    return join(changing, change()), join(constant, change())


assert call() == ((1, 2), (5, 3))
