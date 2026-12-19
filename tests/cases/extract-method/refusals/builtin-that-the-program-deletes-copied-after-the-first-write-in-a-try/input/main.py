import builtins

del builtins.len


def copies(value):
    first = second = "unset"
    try:
        # [
        first = value
        second = len
        # ]
    except NameError:
        pass
    return first, second


assert copies(1) == (1, "unset")
