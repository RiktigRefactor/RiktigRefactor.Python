def names(first):
    # [
    second = first + 1
    third = second + 1
    # ]
    return dir(), third


assert names(1) == (["first", "second", "third"], 3)
