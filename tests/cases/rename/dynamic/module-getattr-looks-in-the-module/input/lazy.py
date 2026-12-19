import lib


def __getattr__(name):
    return getattr(lib, name)
