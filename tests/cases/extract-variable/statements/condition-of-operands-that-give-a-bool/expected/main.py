def cost(age, kinds):
    is_adult = isinstance(age, int) and "adult" in kinds and age >= 18
    if is_adult:
        return 35
    return 0


assert [cost(20, ["adult"]), cost("x", ["adult"]), cost(20, []), cost(5, ["adult"])] == [35, 0, 0, 0]
