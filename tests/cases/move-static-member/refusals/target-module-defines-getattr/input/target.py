def __getattr__(name):
    print("asked for", name)
    raise AttributeError(name)


class Target:
    OTHER = 1
