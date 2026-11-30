def scaled(x, factor=2):
    return x * factor


scaled.__defaults__ = (10,)


def run():
    return scaled(3)  # |scaled


assert run() == 30
