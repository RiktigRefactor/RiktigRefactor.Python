import lib


class K:
    value = lib.f(y=1)
    lib = None


assert K.value == 2
