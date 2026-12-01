def f(a):
    if a:  # |if
        x = t"{a +
        a}"
    else:
        x = t"{a +
        a}"
    return x


assert f(1).interpolations[0].expression == "a +\n        a"
