def choose(condition):
    if condition:
        choice = "yes"  # |choice
    else:
        choice = "no"
    return choice  # the answer


assert choose(True) == "yes"
