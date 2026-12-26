size = 5


def use(items):
    if True or (size := len(items)):  # |if
        pass
    try:
        return size
    except UnboundLocalError:
        return "unbound"


assert use([1]) == "unbound"
