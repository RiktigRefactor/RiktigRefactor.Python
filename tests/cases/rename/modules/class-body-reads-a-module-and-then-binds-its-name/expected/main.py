import lib


class K:
    value = lib.g(x=1)
    lib = None


print(K.value)
assert K.value == 2
