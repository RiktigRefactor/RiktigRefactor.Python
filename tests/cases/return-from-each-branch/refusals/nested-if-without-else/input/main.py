def label(number):
    text = "none"
    if number > 0:
        if number > 9:
            text = "big"
    else:
        text = "negative"
    return text  # |text


assert [label(10), label(5), label(-1)] == ["big", "none", "negative"]
