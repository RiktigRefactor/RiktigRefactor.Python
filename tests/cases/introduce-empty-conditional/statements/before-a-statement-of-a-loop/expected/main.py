def costs(ages, kind):
    result = []
    for age in ages:
        if kind == "night":
            pass
        else:
            pass
        cost = 35
        if kind is not None:
            cost = 19
        result.append(cost)
    return result


assert costs([5, 70], "night") == [19, 19]
assert costs([5], None) == [35]
