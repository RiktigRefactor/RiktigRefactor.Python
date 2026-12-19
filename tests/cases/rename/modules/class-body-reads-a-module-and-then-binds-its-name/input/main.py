import lib


class K:
    value = lib.f(x=1)
    lib = None


assert K.value == 2
