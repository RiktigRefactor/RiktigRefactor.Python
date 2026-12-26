def unit():
    return "metre"  # ["metre"]


def other():
    "metre"


assert unit() == other.__doc__
