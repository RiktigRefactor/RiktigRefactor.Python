def name(value):
    if value == 3:  # [3]
        return "three"
    match value:
        case 3:
            return "never"
        case _:
            return "other"


assert name(3) == "three"
assert name(4) == "other"
