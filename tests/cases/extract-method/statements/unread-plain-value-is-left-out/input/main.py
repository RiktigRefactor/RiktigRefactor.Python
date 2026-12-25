def describe(number):
    result = ""
    # [
    word = ""
    if number == 1:
        word = "one"
    elif number > 1:
        word = "more than " + "one"
    text = f"{word}, {number}"
    is_long = len(text) > 5
    is_known = not is_long
    result = word + "!"
    # ]
    return result


assert [describe(1), describe(2), describe(0)] == ["one!", "more than one!", "!"]
