def fill_cost(res, kind, age):
    if kind == "night":
        cost = 0
        res["cost"] = cost
    elif age < 15:
        cost = 25 + age
        res["cost"] = cost
    else:
        cost = 35
        res["cost"] = cost


def price(kind, age):
    res = {}
    fill_cost(res, kind, age)
    return res["cost"]


assert price("night", 30) == 0
assert price("1jour", 10) == 35
assert price("1jour", 30) == 35
