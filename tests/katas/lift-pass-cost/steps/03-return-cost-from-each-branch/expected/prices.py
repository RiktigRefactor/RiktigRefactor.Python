def fill_cost(res, kind, age):
    def _extracted1(kind, age):
        if kind == "night":
            return 0
        elif age < 15:
            return 25 + age
        else:
            return 35
    cost = _extracted1(kind, age)
    res["cost"] = cost


def price(kind, age):
    res = {}
    fill_cost(res, kind, age)
    return res["cost"]
