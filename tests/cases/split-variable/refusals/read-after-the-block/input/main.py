def f(flag):
    color = "red"
    if flag:
        color = "blue"  # |color
        shown = color
    return color


assert f(True) == "blue"
assert f(False) == "red"
