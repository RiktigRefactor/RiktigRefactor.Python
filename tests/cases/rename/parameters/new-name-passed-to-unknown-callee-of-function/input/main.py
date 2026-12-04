def f(qq=5):  # |qq
    return qq


def call(g):
    try:
        return g(zz=1)
    except TypeError:
        return 'no zz'


print(call(f))
assert call(f) == 'no zz'
