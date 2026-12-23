def fill_cost(res, kind, age):
    if kind == "night":
        cost = 0
    elif age < 15:
        cost = 25
    else:
        cost = 35
    res["cost"] = cost  # |res


def fill(kind, age):
    res = {}
    fill_cost(res, kind, age)
    return res


assert fill("night", 30) == {"cost": 0}
assert fill("1jour", 10) == {"cost": 25}
assert fill("1jour", 30) == {"cost": 35}
