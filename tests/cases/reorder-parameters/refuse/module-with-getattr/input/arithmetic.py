def subtract(a, b):  # |subtract
    return a - b


def __getattr__(name):
    raise AttributeError(name)
