def pick(flag):
    result = "a"  # |result
    if flag:
        result = "b"
    return result


assert pick(True) == "b"
