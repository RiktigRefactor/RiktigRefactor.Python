def fill(res, night):
    if night:
        cost = 0
    else:
        cost = 35
    res["cost"] = cost; res["night"] = night  # |res
    return res


assert fill({}, True) == {"cost": 0, "night": True}
