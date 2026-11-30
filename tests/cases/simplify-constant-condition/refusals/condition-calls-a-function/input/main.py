def len(value):
    return 0


def check():
    if len("ab") == 2:  # |if
        return "two"
    return "other"


assert check() == "other"
