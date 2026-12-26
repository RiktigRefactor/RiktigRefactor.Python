def check(value):  # |check
    return value + 1


ALIAS = "Checked[int, {}]".format("check")


def user(value: ALIAS = 1):
    return check(value)


assert user() == 2
