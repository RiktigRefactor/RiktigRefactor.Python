class Both:
    def __eq__(self, other):
        return True

    def __ne__(self, other):
        return True


def f(x):
    if x == 1:
        if x != 1:  # [x != 1]
            return "both"
    return None


assert f(Both()) == "both"
