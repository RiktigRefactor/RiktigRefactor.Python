choice = "start"


def choose(condition):
    global choice
    if condition:
        choice = "yes"
    else:
        choice = "no"
    return choice  # |choice


assert choose(True) == "yes"
assert choice == "yes"
