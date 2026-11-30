value = "global"


def f():
    try:
        before = value
    except UnboundLocalError:
        before = "unbound"
    value = "local"  # |value
    return before, value


assert f() == ("unbound", "local")
