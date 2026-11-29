def pick(flag):
    if flag:
        result = "a"  # |result
    try:
        return result
    except UnboundLocalError:
        return "unbound"


assert pick(False) == "unbound"
