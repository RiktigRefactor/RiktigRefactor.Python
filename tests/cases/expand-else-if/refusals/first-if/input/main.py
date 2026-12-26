def cost(kind):
    if kind == "night":  # |if
        return 19
    elif kind == "child":
        return 0
    return 35


assert [cost("night"), cost("child"), cost("adult")] == [19, 0, 35]
