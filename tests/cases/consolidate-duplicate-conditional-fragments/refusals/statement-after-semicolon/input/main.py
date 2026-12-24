def fill(res, night):
    if night:  # |if
        cost = 0; res["cost"] = cost
    else:
        cost = 35; res["cost"] = cost
    return res


assert fill({}, True) == {"cost": 0}
