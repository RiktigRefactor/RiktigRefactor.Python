def cost(age, kinds):
    if isinstance(age, int) and "adult" in kinds and age >= 18:  # [isinstance(age, int) and "adult" in kinds and age >= 18]
        return 35
    return 0


assert [cost(20, ["adult"]), cost("x", ["adult"]), cost(20, []), cost(5, ["adult"])] == [35, 0, 0, 0]
