def label(number):
    text = "none"
    other = ""
    if number > 9:
        text = "big"
    else:
        other = "small"
    return text  # |text


assert label(10) == "big"
assert label(1) == "none"
