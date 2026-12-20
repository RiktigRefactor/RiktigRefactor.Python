def f(flag):
    mode = "a"
    mode = "b"  # |mode
    if flag:
        mode = "c"
    return mode


assert f(True) == "c"
assert f(False) == "b"
