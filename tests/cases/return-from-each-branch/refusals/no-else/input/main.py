def label(number):
    text = "small"
    if number > 9:
        text = "big"
    return text  # |text


assert label(10) == "big"
assert label(1) == "small"
