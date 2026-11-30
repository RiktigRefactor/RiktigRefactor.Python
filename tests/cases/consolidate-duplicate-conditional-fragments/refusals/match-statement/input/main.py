def describe(n):
    out = []
    match n:  # |match
        case 0:
            out.append("zero")
        case _:
            out.append("other")
    return out


assert describe(0) == ["zero"]
