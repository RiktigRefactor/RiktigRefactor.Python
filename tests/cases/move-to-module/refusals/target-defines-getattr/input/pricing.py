asked_for = []


def __getattr__(name):
    asked_for.append(name)
    raise AttributeError(name)
