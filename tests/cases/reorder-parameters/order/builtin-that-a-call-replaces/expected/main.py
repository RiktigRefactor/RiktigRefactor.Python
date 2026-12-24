import builtins


def join(b, a):
    return a, b


def replace():
    original, builtins.len = builtins.len, None
    return original


original = len
assert join(a=len, b=replace()) == (original, original)
