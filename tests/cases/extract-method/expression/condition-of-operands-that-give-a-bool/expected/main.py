def is_adult(age, kinds):
    return isinstance(age, int) and "adult" in kinds and age >= 18

def cost(age, kinds):
    if is_adult(age, kinds):
        return 35
    return 0


assert [cost(20, ["adult"]), cost("x", ["adult"]), cost(20, []), cost(5, ["adult"])] == [35, 0, 0, 0]
