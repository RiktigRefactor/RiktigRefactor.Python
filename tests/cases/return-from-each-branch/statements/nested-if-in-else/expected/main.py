def label(number):
    if number > 9:
        return "big"
    else:
        if number > 4:
            return "medium"
        else:
            return "small"


assert label(10) == "big"
assert label(5) == "medium"
assert label(1) == "small"
