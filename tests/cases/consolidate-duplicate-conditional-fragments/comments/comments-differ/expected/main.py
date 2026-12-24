def fill(res, night):
    if night:
        cost = 0
    else:
        cost = 35
    res["cost"] = cost  # day rate
    return res


assert fill({}, True) == {"cost": 0}
