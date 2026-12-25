def cost(kind):
    price = 35
    if kind == "night":
        price = 19
    else:  # |else
        price = 30
        if kind == "child":
            price = 0
    return price


assert [cost("night"), cost("child"), cost("adult")] == [19, 0, 30]
