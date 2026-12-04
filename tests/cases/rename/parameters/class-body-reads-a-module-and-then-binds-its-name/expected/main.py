import lib


class K:
    value = lib.f(y=1)
    lib = None


print(K.value)
assert K.value == 2
