def fill_cost(res, kind, age):
    if kind == "night":
        amount = 0
    elif age < 15:
        amount = 25 + age
    else:
        amount = 35
    res["cost"] = amount


def price(kind, age):
    res = {}
    fill_cost(res, kind, age)
    return res["cost"]


assert price("night", 30) == 0
assert price("1jour", 10) == 35
assert price("1jour", 30) == 35
