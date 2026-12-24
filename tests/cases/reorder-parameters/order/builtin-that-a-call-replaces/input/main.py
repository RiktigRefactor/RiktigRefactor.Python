import builtins


def join(a, b):  # |join
    return a, b


def replace():
    original, builtins.len = builtins.len, None
    return original


original = len
assert join(len, replace()) == (original, original)
