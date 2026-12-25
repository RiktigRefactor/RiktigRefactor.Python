def cost(kind):
    if kind == "night":
        price = 19
    elif kind == "child":  # |elif
        price = 0
    else:
        price = 35
    return price


assert [cost("night"), cost("child"), cost("adult")] == [19, 0, 35]
