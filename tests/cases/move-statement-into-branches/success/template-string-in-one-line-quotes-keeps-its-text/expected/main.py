def f(a):
    if a:
        pass
        x = t"{a +
    a}"
    else:
        pass
        x = t"{a +
    a}"
    return x


assert f(1).interpolations[0].expression == "a +\n    a"
