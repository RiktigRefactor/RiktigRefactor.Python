pending = []


def choose(condition):
    choice = "start"
    pending.append(choice for _ in range(1))
    if condition:
        choice = "yes"
    else:
        choice = "no"
    return choice  # |choice


assert choose(True) == "yes"
assert list(pending[0]) == ["yes"]
