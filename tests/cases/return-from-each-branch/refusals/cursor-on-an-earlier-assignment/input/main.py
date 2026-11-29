def choose(condition):
    if condition:
        choice = "maybe"  # |choice
        choice = "yes"
    else:
        choice = "no"
    return choice


assert choose(True) == "yes"
