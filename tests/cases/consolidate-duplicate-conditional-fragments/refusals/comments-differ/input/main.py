def fill(res, night):
    if night:  # |if
        cost = 0
        res["cost"] = cost  # night rate
    else:
        cost = 35
        res["cost"] = cost  # day rate
    return res


assert fill({}, True) == {"cost": 0}
