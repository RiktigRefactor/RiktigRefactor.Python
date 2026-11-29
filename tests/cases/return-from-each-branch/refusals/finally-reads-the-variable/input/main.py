seen = []


def choose(condition):
    try:
        if condition:
            choice = "yes"
        else:
            choice = "no"
        return choice  # |choice
    finally:
        seen.append(choice)


assert choose(True) == "yes"
assert seen == ["yes"]
