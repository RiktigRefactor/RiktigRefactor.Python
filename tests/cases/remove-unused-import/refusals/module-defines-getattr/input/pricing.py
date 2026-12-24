asked_for = []


def double(value):
    return value * 2


def __getattr__(name):
    asked_for.append(name)
    raise AttributeError(name)
