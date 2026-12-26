def cost(kind):
    price = 35
    if kind == "night":
        price = 19
    else:  # |else
        if kind == "child":
            price = 0
        price = price + 1
    return price


assert [cost("night"), cost("child"), cost("adult")] == [19, 1, 36]
