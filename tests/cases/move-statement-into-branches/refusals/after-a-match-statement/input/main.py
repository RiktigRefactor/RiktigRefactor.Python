def describe(n):
    out = []
    match n:
        case 0:
            out.append("zero")
        case _:
            out.append("other")
    return out  # |return


assert describe(0) == ["zero"]
