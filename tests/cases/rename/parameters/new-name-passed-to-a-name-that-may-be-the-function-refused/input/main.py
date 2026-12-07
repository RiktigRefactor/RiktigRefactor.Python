def f(qq=5):  # |qq
    return qq


def g(zz=0):
    return zz


def choose(flag):
    return f if flag else g


pick = choose(True)
try:
    result = pick(zz=2)
except TypeError:
    result = "f has no zz"
assert result == "f has no zz"
assert g(zz=1) == 1
