def fill_cost(res, kind):
    if kind == "night":
        cost = 0
        res["cost"] = cost
    elif kind == "closed":
        return None
    else:
        cost = 35
        res["cost"] = cost
    return res


assert fill_cost({}, "night") == {"cost": 0}
assert fill_cost({}, "closed") is None
assert fill_cost({}, "day") == {"cost": 35}
