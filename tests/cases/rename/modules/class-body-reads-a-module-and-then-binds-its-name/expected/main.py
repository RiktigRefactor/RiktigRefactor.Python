import lib


class K:
    value = lib.g(x=1)
    lib = None


assert K.value == 2
