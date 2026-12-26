def cost(kind):
    if kind == "night":
        return 19
    elif kind == "season":
        return 0
    else:
        if kind == "child":  # |if
            return 1
        elif kind == "senior":
            return 2
    return 35


assert [cost(k) for k in ("night", "season", "child", "senior", "")] == [19, 0, 1, 2, 35]
