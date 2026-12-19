import inspect


def f():
    secret = 41  # |secret

    def inner():
        return secret

    return inspect.getclosurevars(inner).nonlocals["secret"]


assert f() == 41
