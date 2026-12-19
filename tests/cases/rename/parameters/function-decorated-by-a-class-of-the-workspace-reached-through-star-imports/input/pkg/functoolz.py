__all__ = ("curry", "identity")

class curry:
    def __init__(self, func):
        self.func = func

    def __call__(self, *args):
        return self.func(*args)


def identity(x):
    return x
