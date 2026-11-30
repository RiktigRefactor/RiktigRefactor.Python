def fill(res, night):
    if night: res["cost"] = 0  # |if
    else: res["cost"] = 0
    return res


assert fill({}, True) == {"cost": 0}
