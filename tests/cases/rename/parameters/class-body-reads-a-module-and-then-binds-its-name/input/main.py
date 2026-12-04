import lib


class K:
    value = lib.f(x=1)
    lib = None


print(K.value)
assert K.value == 2
