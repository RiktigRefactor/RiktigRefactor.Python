calls = []


def choose(condition):
    if condition:
        choice = "yes"
    else:
        choice = "no"
    calls.append(choice)
    return choice  # |choice


assert choose(True) == "yes"
assert calls == ["yes"]
