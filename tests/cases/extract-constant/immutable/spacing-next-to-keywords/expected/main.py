YES = "yes"


def pick(flag):
    return YES if flag else"no"


assert pick(True) == "yes"
assert pick(False) == "no"
