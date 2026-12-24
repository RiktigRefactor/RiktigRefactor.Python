def fill_cost(res, kind, age):
    def _extracted1(kind, age):
        if kind == "night":
            cost = 0
        elif age < 15:
            cost = 25 + age
        else:
            cost = 35
        return cost
    cost = _extracted1(kind, age)
    res["cost"] = cost


def price(kind, age):
    res = {}
    fill_cost(res, kind, age)
    return res["cost"]
