def cost(kind):
    if kind == "night":
        price = 19
    else:  # |else
        if kind == "child":
            price = 0
        else:
            price = 35
    return price


assert [cost("night"), cost("child"), cost("adult")] == [19, 0, 35]
