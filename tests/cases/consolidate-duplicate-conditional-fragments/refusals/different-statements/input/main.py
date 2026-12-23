def fill(res, night):
    if night:  # |if
        cost = 0
        res["cost"] = cost
    else:
        cost = 35
        res["price"] = cost


res = {}
fill(res, True)
fill(res, False)
assert res == {"cost": 0, "price": 35}
