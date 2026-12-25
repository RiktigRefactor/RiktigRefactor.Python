def name(value):
    if value is None:  # [None]
        return "nothing"
    match value:
        case None:
            return "never"
        case _:
            return "something"


assert name(None) == "nothing"
assert name(1) == "something"
