def use(flag):
    if flag:
        kind = "x"
    result = flag  # |result
    if flag:
        result = kind
    return result


assert use(False) is False
assert use(True) == "x"
