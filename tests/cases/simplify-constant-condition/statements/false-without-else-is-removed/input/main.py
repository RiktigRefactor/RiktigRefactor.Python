def describe(count):
    words = []
    if "debug" == "release":  # |if
        words.append("debugging")
        words.append("on")
    words.append(str(count))
    return words


assert describe(3) == ["3"]
