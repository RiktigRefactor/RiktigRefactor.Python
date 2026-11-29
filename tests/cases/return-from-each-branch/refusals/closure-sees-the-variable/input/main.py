getters = []


def choose(condition):
    choice = "start"
    getters.append(lambda: choice)
    if condition:
        choice = "yes"
    else:
        choice = "no"
    return choice  # |choice


assert choose(True) == "yes"
assert getters[0]() == "yes"
