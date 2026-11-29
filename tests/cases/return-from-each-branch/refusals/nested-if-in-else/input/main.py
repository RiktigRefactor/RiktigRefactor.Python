def label(number):
    if number > 9:
        text = "big"
    else:
        if number > 4:
            text = "medium"
        else:
            text = "small"
    return text  # |text


assert label(10) == "big"
assert label(5) == "medium"
assert label(1) == "small"
